"""Hand checks for a synthetic group expiring in July."""
from datetime import date

import pytest

from fsr.renewal.cutoffs import DayEnd, Reading, Trace, compare
from fsr.renewal.roster import build_roster

EARLY = "2035-08-01"
COMMON = "2035-08-31"
EDIT = Trace((("active", "unpaid"),), True)


def base(**kw):
    return dict(dict(org="POOL", vin="V1", unit="U1", serial="S1", key="K",
                     status="active", expiry="2035-07-01", current_generation=True), **kw)


def group(*rows):
    return build_roster(date(2035, 6, 28), "2035-07", rows or [base()])


def row(**kw):
    result = base(expiry="2036-07-01")
    del result["key"]
    return dict(result, returned=None) | kw


def read(trace, **kw):
    kwargs = dict(status="unpaid") | kw
    return compare(group(), {COMMON: [row(**kwargs)]},
                   conditional=DayEnd(COMMON, {"K": trace}))["conditional"][0]


def test_equal_day_is_too_early_and_an_assumption_cannot_change_the_operating_view():
    lists = {"2035-09-01": [row(status="deleted")], COMMON: [row(status="unpaid", serial="S2")],
             "2035-07-31": [row(status="inactive")], EARLY: [row()], "2035-08-30": [row()]}
    before = compare(group(), lists)
    cuts = compare(group(), lists, conditional=DayEnd(COMMON, {"K": EDIT}))
    assert set(before) == {"common", "individual"}
    assert set(cuts) == set(before) | {"conditional"}
    assert all(before[k] == cuts[k] for k in before)
    assert cuts["common"] == (Reading("K", "POOL", "common", COMMON, "2035-08-30",
                                      "pending", "pending: unpaid", ("device changed",),
                                      "organisation + VIN", "unchanged"),)
    assert cuts["individual"] == (Reading("K", "POOL", "individual", EARLY, "2035-07-31",
                                          "renewed", "renewed", (), "organisation + VIN", "unchanged"),)
    assert cuts["conditional"] == (Reading("K", "POOL", "conditional", COMMON, "2035-08-30",
                                           "renewed", "renewed", ("device changed",),
                                           "organisation + VIN", "reversed to day start"),)
    assert lists[COMMON][0]["status"] == "unpaid"


def test_individual_coverage_does_not_unlock_common_results():
    roster = group(base(), base(key="M", vin="V2", expiry="2035-07-31"))
    result = compare(roster, {EARLY: [row()]})
    assert [r.outcome for r in result["individual"]] == ["renewed", "immature"]
    for r in (*result["common"], result["individual"][1]):
        assert r.snapshot is r.through is None
        assert (r.outcome, r.reason, r.flags, r.match, r.boundary_check) == (
            "immature", "awaiting coverage", (), "not read", "not read")
    assert compare(group(), {})["common"][0].outcome == "immature"


@pytest.mark.parametrize("trace,why", [
    (Trace((), True), "insufficient attribution"),
    (Trace(EDIT.edits, False), "insufficient attribution"),
    (Trace(EDIT.edits, True, next_start="active"), "next-day conflict"),
    (Trace(EDIT.edits, True, (("2035-08-30", "active", "unpaid"),)), "earlier contradiction"),
    (Trace((("active", "suspended"),), True), "no order"),
    (Trace((("unpaid", "active"),), True), "ambiguous cut"),
    (Trace((("unpaid", "active"), ("active", "unpaid")), True), "several ends"),
    (Trace((("unpaid", "unpaid"),), True), "no change"),
])
def test_no_selective_reversal(trace, why):
    r = read(trace)
    assert (r.outcome, r.reason, r.boundary_check) == ("pending", "pending: unpaid", why)


def test_order_is_solved_and_a_later_status_can_only_veto():
    trace = Trace((("suspended", "unpaid"), ("active", "suspended")), True,
                  (("2035-08-30", "inactive", "active"),), "unpaid")
    assert read(trace).outcome == "renewed"
    assert read(EDIT, status="").boundary_check == "missing boundary status"
    assert read(EDIT, returned="2035-08-01").flags == ("return date present",)


@pytest.mark.parametrize("trace", [
    Trace(EDIT.edits, True, ((COMMON, "inactive", "active"),)),
    Trace(EDIT.edits, True, (("2035-09-01", "inactive", "active"),)),
    Trace((("", "unpaid"),), True), Trace((("ACTIVE", "unpaid"),), True),
    Trace((("fake", "unpaid"),), True), Trace(EDIT.edits, True, next_start="bad"),
])
def test_unusable_boundary_inputs(trace):
    with pytest.raises(ValueError):
        read(trace)


@pytest.mark.parametrize("source", [None, EARLY, "2035-09-01"])
def test_assumption_has_to_name_the_selected_snapshot(source):
    with pytest.raises(ValueError):
        compare(group(), {COMMON: [row()]}, conditional=DayEnd(source, {}))
    with pytest.raises(ValueError):
        compare(group(), {}, conditional=DayEnd(source, {}))
    with pytest.raises(ValueError):
        compare(group(), {COMMON: [row()]}, conditional=DayEnd(COMMON, {"other": EDIT}))


@pytest.mark.parametrize("missing", ["status", "expiry", "returned", None])
def test_absent_columns_cannot_close_a_subscription(missing):
    r = row(status="deleted", expiry="2035-07-01")
    if missing:
        del r[missing]
    else:
        r["status"] = None
    cuts = compare(group(), {COMMON: [r]}, conditional=DayEnd(COMMON, {"K": EDIT}))
    for view in cuts.values():
        assert view[0].reason == "pending: incomplete row"
        assert view[0].boundary_check == "missing evidence" and view[0].flags == ()


@pytest.mark.parametrize("values,reason", [
    (dict(status=""), "not renewed: blank status"),
    (dict(status="deleted"), "not renewed: deleted"),
    (dict(returned="2035-06-30"), "not renewed: ended early"),
    (dict(returned="2035-07-01"), "not renewed: returned"),
    (dict(status="inactive", current_generation=False), "not renewed: old device closed"),
    (dict(expiry=None), "pending: missing expiry"),
    (dict(status="active"), "pending: expired but still active"),
    (dict(expiry="2035-08-01"), "extended"),
])
def test_preserve_detail(values, reason):
    record = row(expiry="2035-07-01") | values
    r, = compare(group(), {COMMON: [record]})["common"]
    assert r.reason == reason and r.outcome == reason.split(":")[0]


@pytest.mark.parametrize("rows,fragment", [
    ([row(vin="V2")], "another VIN"), ([row(), row()], "several rows"),
    ([row(org="POOL 2")], "not found"),
])
def test_partial_or_ambiguous_matches_are_not_eligible_for_a_reversal(rows, fragment):
    cuts = compare(group(), {COMMON: rows}, conditional=DayEnd(COMMON, {"K": EDIT}))
    for view in cuts.values():
        assert fragment in view[0].reason
        assert view[0].boundary_check == "identity hold"


def test_all_owners_are_checked_even_before_the_other_owner_matures():
    roster = group(base(), base(key="L", vin=None, expiry="2035-07-31"))
    cuts = compare(roster, {COMMON: [row()], EARLY: [row()]}, conditional=DayEnd(COMMON, {"K": EDIT}))
    for view in cuts.values():
        assert all("multiple subscriptions" in r.reason and r.outcome == "pending" for r in view)
        assert all(r.boundary_check == "identity hold" for r in view)


def test_exchange_is_held_only_inside_the_relevant_window():
    event = {"day": "2035-08-01", "org": "POOL", "out": ["U1"], "in": ["U9"]}
    cuts = compare(group(), {COMMON: [row()], EARLY: [row()]}, exchanges=iter([event]))
    assert cuts["common"][0].reason == "pending: vehicle exchange on record"
    assert cuts["individual"][0].outcome == "renewed"


@pytest.mark.parametrize("snapshots", [[], {COMMON: []}, {COMMON: iter([row()])}, {COMMON: [row(org=None)]}])
def test_snapshot_contract(snapshots):
    with pytest.raises(ValueError):
        compare(group(), snapshots)


def test_no_empty_rosters_or_aliases():
    for data in (base(org="Pool"), base(status="inactive")):
        with pytest.raises(ValueError):
            compare(group(data), {COMMON: [row()]})


@pytest.mark.parametrize("day, expected", [
    ("2035-06-27", "renewed"),
    ("2035-06-28", "pending: vehicle exchange on record"),
    ("2035-06-30", "pending: vehicle exchange on record"),
    ("2035-08-30", "pending: vehicle exchange on record"),
    ("2035-08-31", "renewed"),
])
def test_exchange_window_includes_the_roster_day_and_last_covered_day(day, expected):
    move = {"org": "POOL", "day": day, "out": ["U1"], "in": ["U9"]}
    readings = compare(group(), {COMMON: [row()]}, exchanges=[move])
    for mode in ("common", "individual"):
        item, = readings[mode]
        assert item.reason == expected
        assert item.through == "2035-08-30"


def test_incomplete_status_still_affects_joint_ownership():
    terms = group(base(contract="2033-01-01"),
                  base(key="L", unit="U2", vin="V2", serial="S2", contract="2033-01-01"))
    old = row(status="deleted", expiry="2035-07-01", contract="2033-01-01")
    new = row(unit="U9", vin="V2", contract="2033-01-01")
    other = row(org="OTHER", unit="U3", vin="V3", status=None)
    move = {"org": "POOL", "day": "2035-07-20", "out": ["U1"], "in": ["U9"]}
    expected = "pending: pairing (multiple subscriptions claim the same later row)"
    for snapshot in ([old, new, other], [other, new, old]):
        readings = compare(terms, {COMMON: snapshot}, exchanges=[move])
        assert {r.key: r.reason for r in readings["common"]} == {"K": expected, "L": expected}


def test_blank_transition_stops_the_comparison_but_an_omitted_trace_is_local():
    terms = group(base(), base(key="L", unit="U2", vin="V2", serial="S2"))
    snapshot = [row(status="deleted", expiry="2035-07-01"),
                row(unit="U2", vin="V2", serial="S2", status="unpaid")]
    bad = DayEnd(COMMON, {"K": Trace((("", "deleted"),), True), "L": EDIT})
    with pytest.raises(ValueError, match="normalised status transition"):
        compare(terms, {COMMON: snapshot}, conditional=bad)
    result = compare(terms, {COMMON: snapshot}, conditional=DayEnd(COMMON, {"L": EDIT}))
    assert [x.reason for x in result["conditional"]] == ["not renewed: deleted", "renewed"]
    assert [x.reason for x in result["common"]] == ["not renewed: deleted", "pending: unpaid"]
