"""Synthetic guardrails for shared ownership, reversal and incomplete months."""
from dataclasses import FrozenInstanceError
from datetime import date

import pytest

from fsr.renewal import cutoffs
from fsr.renewal.cutoffs import DayEnd, Reading, Trace, compare
from fsr.renewal.roster import build_roster

DAY = "2035-08-31"
EDIT = Trace((("active", "unpaid"),), True)


def base(**changes):
    return dict(org="NORTH", key="A", vin="V1", serial="S1", unit="U1",
                status="active", expiry="2035-07-01", current_generation=True) | changes


def later(**changes):
    row = base(expiry="2036-07-01", returned=None)
    del row["key"]
    return row | changes


def roster(*rows):
    return build_roster(date(2035, 6, 28), "2035-07", rows or [base()])


def conditional(trace, **changes):
    rows = (later(**(dict(status="unpaid") | changes)),)
    return compare(roster(), {DAY: rows}, conditional=DayEnd(DAY, {"A": trace}))["conditional"][0]


def test_attribution_before_status_and_ambiguity_before_next_day():
    assert conditional(Trace((), False), status="").boundary_check == "insufficient attribution"
    trace = Trace((("unpaid", "active"),), True, next_start="active")
    assert conditional(trace).boundary_check == "ambiguous cut"


def test_all_earlier_edits_must_connect():
    recent = ("2035-08-30", "inactive", "active")
    prior = ("2035-08-29", "deleted", "inactive")
    assert conditional(Trace(EDIT.edits, True, (recent, prior))).outcome == "renewed"
    broken = ("2035-08-29", "deleted", "suspended")
    assert conditional(Trace(EDIT.edits, True, (recent, broken))).boundary_check == "earlier contradiction"


@pytest.mark.parametrize("trace", [
    Trace(EDIT.edits, True, (("2035-08-30", "Deleted", "active"),)),
    Trace(EDIT.edits, True, (("2035-08-30", "deleted", " ACTIVE"),)),
    Trace((("active", "Unpaid"),), True),
    Trace(EDIT.edits, True, next_start=""),
])
def test_normalisation_applies_to_every_endpoint(trace):
    with pytest.raises(ValueError, match="normalised status transition"):
        conditional(trace)


def test_duplicate_edges_can_have_several_orders_but_only_one_possible_cut_position():
    edits = (("active", "suspended"), ("suspended", "active"),
             ("active", "suspended"), ("suspended", "unpaid"))
    result = conditional(Trace(edits, True))
    assert (result.outcome, result.boundary_check) == ("renewed", "reversed to day start")
    twice = (("active", "unpaid"), ("unpaid", "inactive"), ("inactive", "unpaid"))
    assert conditional(Trace(twice, True)).boundary_check == "ambiguous cut"


def test_reversed_status_drives_the_detailed_reason_too():
    result = conditional(Trace((("deleted", "unpaid"),), True), expiry="2035-07-01")
    assert (result.outcome, result.reason, result.boundary_check) == (
        "not renewed", "not renewed: deleted", "reversed to day start")
    held = conditional(Trace((), False), status="deleted", expiry="2035-07-01")
    assert held.reason == "not renewed: deleted"


def test_old_device_precedes_early_return_and_flags_are_stable_after_reversal(monkeypatch):
    observed = cutoffs.observed

    def alternate_iteration(*args):
        reason, flags = observed(*args)
        return reason, sorted(flags, reverse=True)

    monkeypatch.setattr(cutoffs, "observed", alternate_iteration)
    result = conditional(Trace((("inactive", "unpaid"),), True), expiry="2035-07-01",
                         current_generation=False, returned="2035-06-29", serial="S2")
    assert result.reason == "not renewed: old device closed"
    assert result.flags == ("device changed", "ended early", "old device closed")


def test_exchanges_take_priority_over_missing_columns_without_fabricating_status():
    event = dict(day="2035-08-01", org="NORTH", out=["U1"], **{"in": ["U3"]})
    retired = later(status="deleted", returned="2035-07-05")
    del retired["expiry"]
    result = compare(roster(), {DAY: [retired]}, exchanges=[event])["common"][0]
    assert (result.reason, result.boundary_check) == ("pending: vehicle exchange on record", "identity hold")
    assert result.flags == ("return date on retired unit", "vehicle exchange on record")
    result = compare(roster(), {DAY: [later()]}, exchanges=[event])["common"][0]
    assert result.boundary_check == "identity hold"


def test_a_traceable_transfer_can_compete_even_under_the_hold_policy():
    first = base(contract="2034-07-01")
    second = base(key="B", vin="V2", unit="U2", serial="S2")
    event = {"day": "2035-08-01", "org": "NORTH", "out": ["U1"], "in": ["U2"]}
    rows = [later(status="deleted", expiry=first["expiry"]),
            later(vin="V2", unit="U2", contract=first["contract"])]
    results = compare(roster(first, second), {DAY: rows}, exchanges=[event])["common"]
    assert all("multiple subscriptions" in r.reason and r.boundary_check == "identity hold"
               for r in results)


def test_a_missing_status_does_not_imply_a_known_blank_even_during_contention():
    rows = [later(status=None, expiry="2035-07-01")]
    results = compare(roster(base(), base(key="B", vin=None)), {DAY: rows})["common"]
    for result in results:
        assert result.flags == ("multiple subscriptions claim the same later row",)
        assert result.boundary_check == "identity hold"
    assert rows[0]["status"] is None


def test_incomplete_row_does_not_keep_a_device_change_flag():
    row = later(serial="S2")
    del row["returned"]
    result = compare(roster(), {DAY: [row]})["common"][0]
    assert (result.reason, result.flags) == ("pending: incomplete row", ())


def test_noninitial_member_is_validated_and_has_its_own_unit_trace():
    second = base(key="B", vin=None, unit="unit  two", org="EAST")
    rows = (later(), later(org="EAST", vin=None, unit="UNIT TWO", status="unpaid"))
    assumption = DayEnd(DAY, {"B": EDIT})
    result = compare(roster(base(), second), {DAY: rows}, conditional=assumption)
    assert result["common"][1].outcome == "pending"
    assert result["conditional"][1].outcome == "renewed"
    with pytest.raises(ValueError, match="canonical"):
        compare(roster(base(), second | {"org": "East"}), {DAY: rows})


def test_immature_readings_retain_every_key_organisation_and_mode():
    second = base(key="B", vin="V2", org="EAST")
    results = compare(roster(base(), second), {})
    for mode in ("common", "individual"):
        assert results[mode] == tuple(
            Reading(key, org, mode, None, None, "immature", "awaiting coverage", (), "not read", "not read")
            for key, org in (("A", "NORTH"), ("B", "EAST"))
        )


def test_records_cannot_be_rebound_and_empty_snapshots_fail_before_matching():
    assumption = DayEnd(DAY, {"A": EDIT})
    result = conditional(EDIT)
    for item, name in ((assumption, "day"), (assumption.traces["A"], "unique"), (result, "reason")):
        with pytest.raises(FrozenInstanceError):
            setattr(item, name, getattr(item, name))
    with pytest.raises(ValueError, match="complete nonempty snapshot"):
        compare(roster(), {DAY: ()})


def test_one_joint_assessment_per_snapshot_and_evidence_policy(monkeypatch):
    classify = cutoffs.classify_cohort_with_exchanges
    calls = []

    def count_calls(bases, *args):
        calls.append(len(bases))
        return classify(bases, *args)

    monkeypatch.setattr(cutoffs, "classify_cohort_with_exchanges", count_calls)
    second = base(key="B", vin="V2")
    compare(roster(base(), second), {DAY: [later(), later(vin="V2")]},
            conditional=DayEnd(DAY, {"A": EDIT}))
    assert calls == [2, 2]


def test_explicitly_present_trace_is_evaluated_independently_of_its_truth_value():
    class AlternateTrace(Trace):
        def __bool__(self):
            return False

    assert conditional(AlternateTrace(EDIT.edits, True)).outcome == "renewed"


def test_traceable_exchange_alone_cannot_switch_the_policy_to_continuation():
    first = base(contract="2034-07-01")
    event = {"day": "2035-08-01", "org": "NORTH", "out": ["U1"], "in": ["U2"]}
    rows = [later(status="deleted", expiry=first["expiry"]),
            later(vin="V2", unit="U2", contract=first["contract"])]
    held, = compare(roster(first), {DAY: rows}, exchanges=[event])["common"]
    assert held.reason == "pending: vehicle exchange on record"
