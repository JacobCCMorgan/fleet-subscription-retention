"""Synthetic boundary cases for vehicle exchanges and competing claims."""
from copy import deepcopy

import pytest

from conftest import LIST_DAY, make_row
from dialect import DIALECT, log_row
from fsr.changelog import exchange_groups
from fsr.exchange import HELD, classify_cohort_with_exchanges, classify_with_exchanges, continuation
from fsr.rules import classify

START = "2031-08-02"
DAY = "2031-08-10"
FOLLOW = "continue when proven"
BASE = make_row(org="ORG A (1)", contract="2029-08-20")
OLD = dict(BASE, status="deleted", serial="")
NEW = dict(BASE, vin="VIN9", unit="U9", expiry="2032-08-20")
GROUP = {"day": DAY, "org": "ORG A", "out": ["U1"], "in": ["U9"]}
OTHER = dict(BASE, vin="VIN9", unit="U9", serial="SN9", contract="2030-01-01")


def assess(base=BASE, later=(OLD, NEW), groups=(GROUP,), policy=FOLLOW):
    return classify_with_exchanges(base, later, LIST_DAY, groups, START, policy)


@pytest.mark.parametrize("org", [None, ""])
def test_missing_names_never_match_even_when_both_snapshots_and_the_log_agree(org):
    base, group = dict(BASE, org=org), dict(GROUP, org=org)
    later = [dict(row, org=org) for row in (OLD, NEW)]
    assert assess(base, later, [group]) == dict(classify(base, later, LIST_DAY),
                                               snapshot_only="pending: pairing (the row has no organisation)",
                                               exchange=None)
    assert continuation(base, group, later)[0] is None


def test_a_missing_organisation_field_keeps_the_original_pairing_result():
    base = {key: value for key, value in BASE.items() if key != "org"}
    for groups in ([], [GROUP]):
        result = assess(base, groups=groups)
        assert result["outcome"].startswith("pending: pairing")
        assert result["exchange"] is None


@pytest.mark.parametrize("unknown", [dict(org=None), dict(org=""), {}])
def test_unrelated_unnamed_rows_do_not_interfere_with_a_match(unknown):
    row = dict(status="active", unit="U9", vin="VIN9", **unknown)
    assert assess(later=[row, OLD, NEW])["outcome"] == "renewed"


def test_an_active_serial_conflict_still_counts_even_without_an_organisation():
    other = make_row(org=None)
    result = assess(later=[OLD, NEW, other])
    assert result["outcome"] == HELD
    assert "another active row" in result["exchange"]


@pytest.mark.parametrize("number", [None, "", " ", "?", "undefined"])
def test_empty_or_placeholder_identifiers_cannot_prove_an_exchange(number):
    group = dict(GROUP, **{"in": [number]})
    assert assess(later=[OLD, dict(NEW, unit="")], groups=[group])["outcome"] == HELD
    assert continuation(BASE, dict(GROUP, out=[number]), [OLD, NEW])[0] is None


def test_a_missing_base_unit_does_not_match_an_empty_retirement():
    base, group = dict(BASE, unit=None), dict(GROUP, out=[None])
    assert assess(base, groups=[group])["exchange"] is None
    assert continuation(base, group, [OLD, NEW])[0] is None


def test_units_are_normalised_on_both_the_log_and_snapshot_sides():
    groups = exchange_groups([log_row(DAY, "UNIT u1 RETIRED BY SWAP"),
                              log_row(DAY, "UNIT u9 STARTED BY SWAP")], DIALECT)
    base = dict(BASE, unit="u1")
    later = [dict(OLD, unit="u1"), dict(NEW, unit="u9")]
    assert assess(base, later, groups, "hold")["outcome"] == HELD
    assert assess(base, later, groups)["outcome"] == "renewed"


def test_repeated_spaces_tabs_and_case_do_not_hide_an_exchange():
    group = dict(GROUP, org=" Org  a ", out=["a  1"], **{"in": ["B 2"]})
    base = dict(BASE, org="Org\tA (1)", unit="A 1")
    later = [dict(OLD, unit="a\t1"), dict(NEW, unit="b   2", org="Org  A (1)")]
    assert assess(base, later, [group], "hold")["outcome"] == HELD
    assert assess(base, later, [group])["outcome"] == "renewed"


@pytest.mark.parametrize("later", [dict(NEW, unit="u9", vin="VIN7", status="deleted"),
                                   dict(OLD, org="org  a (1)", unit="u1", vin="VIN8")])
def test_normalisation_does_not_collapse_competing_physical_rows(later):
    assert assess(later=[OLD, NEW, later])["outcome"] == HELD


def test_distinct_exchange_groups_on_the_same_day_cannot_appear_unique_after_normalisation():
    other = {"day": DAY, "org": "org  a", "out": ["U2"], "in": ["U3"]}
    for groups in ([GROUP, other], [other, GROUP]):
        result = assess(groups=groups)
        assert result["outcome"] == HELD
        assert "same organisation that day" in result["exchange"]


@pytest.mark.parametrize("group", [dict(GROUP, day=""), dict(GROUP, day=None),
                                   {key: value for key, value in GROUP.items() if key != "day"}])
def test_an_undated_retirement_keeps_the_doubt_even_alongside_a_dated_pair(group):
    for groups in ([group], [GROUP, group]):
        for policy in ("hold", FOLLOW):
            result = assess(groups=groups, policy=policy)
            assert result["outcome"] == HELD
            assert "no date" in result["exchange"]
    assert continuation(BASE, group, [OLD, NEW])[0] is None


def test_the_reason_for_a_missing_creation_is_not_a_multiple_exchange():
    result = assess(groups=[dict(GROUP, **{"in": []})])
    assert result["outcome"] == HELD
    assert "missing" in result["exchange"]


@pytest.mark.parametrize("status", ["unpaid", "suspended", "", "none", None])
def test_a_pending_or_unknown_retirement_status_is_not_a_confirmed_closure(status):
    assert assess(later=[dict(OLD, status=status), NEW])["outcome"] == HELD


def test_an_explicit_inactive_status_can_support_an_otherwise_proven_exchange():
    assert assess(later=[dict(OLD, status="inactive"), NEW])["outcome"] == "renewed"


def test_continuation_captures_a_one_pass_snapshot_and_checks_the_base_unit():
    rows = [OLD, NEW]
    assert continuation(BASE, GROUP, iter(rows)) == continuation(BASE, GROUP, rows)
    assert continuation(dict(BASE, unit="U8"), GROUP, rows)[0] is None
    assert continuation(BASE, dict(GROUP, **{"in": ["u1"]}), [OLD, dict(NEW, unit="U1")])[0] is None


@pytest.mark.parametrize("change", [dict(contract=""), dict(serial="")])
def test_absence_on_both_sides_is_not_evidence(change):
    assert continuation(dict(BASE, **change), GROUP, [OLD, dict(NEW, **change)])[0] is None


def test_direct_continuation_validates_contract_and_exchange_dates():
    bad = dict(contract="2029-02-29")
    with pytest.raises(ValueError):
        continuation(dict(BASE, **bad), GROUP, [OLD, dict(NEW, **bad)])
    with pytest.raises(ValueError):
        continuation(BASE, dict(GROUP, day="2031-8-10"), [OLD, NEW])


def test_exchange_classification_requires_an_ordered_snapshot_window():
    with pytest.raises(ValueError, match="follow"):
        classify_with_exchanges(BASE, [OLD, NEW], START, [GROUP], LIST_DAY)


@pytest.mark.parametrize("field", ["in", "out"])
def test_unit_collections_cannot_be_strings_or_consumable_iterators(field):
    for invalid in ("U1", iter(["U1"])):
        with pytest.raises(ValueError, match="lists or tuples"):
            assess(groups=[dict(GROUP, **{field: invalid})])


@pytest.mark.parametrize("cohort", [[BASE, OTHER], [OTHER, BASE]])
def test_competing_vin_and_exchange_claims_are_held_together_in_either_order(cohort):
    results = classify_cohort_with_exchanges(cohort, [OLD, NEW], LIST_DAY, iter([GROUP]), START, FOLLOW)
    assert [row["snapshot_only"] for row in results] == [
        "renewed" if base is OTHER else "not renewed" for base in cohort
    ]
    for result in results:
        assert result["outcome"].startswith("pending: pairing")
        assert "multiple subscriptions" in result["found_by"]
        assert "identity continued to the created unit" not in result["flags"]
        assert result["evidence"] == []


def test_cohort_holds_a_shared_destination_even_when_both_claims_follow_exchanges():
    other = dict(BASE, vin="VIN2", unit="U2")
    second = dict(GROUP, day="2031-08-11", out=["U2"])
    later = [OLD, NEW, dict(OLD, vin="VIN2", unit="U2")]
    decisions = classify_cohort_with_exchanges([BASE, other], later, LIST_DAY, [GROUP, second], START, FOLLOW)
    assert all(row["outcome"].startswith("pending: pairing") for row in decisions)


def test_an_immature_claim_remains_immature_even_in_a_collision():
    results = classify_cohort_with_exchanges([BASE, OTHER], [OLD, NEW], "2031-09-10", [GROUP], START, FOLLOW)
    for result in results:
        assert result["outcome"] == "immature"
        assert result["observed"].startswith("pending: pairing")


def test_a_held_exchange_still_reserves_the_destination_for_the_joint_check():
    results = classify_cohort_with_exchanges([BASE, OTHER], [OLD, NEW], LIST_DAY, [GROUP], START)
    assert [row["snapshot_only"] for row in results] == ["not renewed", "renewed"]
    for row in results:
        assert row["outcome"].startswith("pending: pairing")
        assert "multiple subscriptions" in row["found_by"]
        assert row["evidence"] == []
        assert "identity continued to the created unit" not in row["flags"]


def test_snapshot_collisions_remain_pending_after_company_and_unit_normalisation():
    other = dict(OTHER, org="Org  A (1)", vin="", unit="u9")
    results = classify_cohort_with_exchanges([OTHER, other], [NEW], LIST_DAY, [], START)
    assert all(row["outcome"].startswith("pending: pairing") for row in results)
    assert all(row["outcome"] == row["snapshot_only"] for row in results)


def test_normalisation_does_not_mutate_the_cohort_or_later_snapshot():
    inputs = ([dict(BASE, org="Org A (1)")], [dict(OLD, unit="u1"), NEW], LIST_DAY, [GROUP], START)
    before = deepcopy(inputs)
    assert classify_cohort_with_exchanges(*inputs, policy=FOLLOW)[0]["outcome"] == "renewed"
    assert inputs == before


def test_duplicate_base_identities_are_rejected_after_normalisation():
    with pytest.raises(ValueError, match="duplicate"):
        classify_cohort_with_exchanges([BASE, dict(BASE, org="Org  A (1)")], [OLD, NEW], LIST_DAY, [GROUP], START)


@pytest.mark.parametrize("cohort,later,policy", [([], [OLD], "hold"), ([BASE], [], "hold"),
                                                ([BASE], [OLD], "guess")])
def test_a_cohort_check_needs_both_inputs_and_a_known_policy(cohort, later, policy):
    with pytest.raises(ValueError):
        classify_cohort_with_exchanges(cohort, later, LIST_DAY, [GROUP], START, policy)


@pytest.mark.parametrize("key", ["serial", "vin"])
@pytest.mark.parametrize("value", ["undefined", "not   available"])
def test_matching_placeholders_cannot_prove_a_handover(key, value):
    base = dict(BASE, **{key: value})
    later = [dict(OLD, vin=value), NEW] if key == "vin" else [OLD, dict(NEW, serial=value)]
    assert continuation(base, GROUP, later)[0] is None
    with pytest.raises(ValueError, match="placeholder"):
        classify_cohort_with_exchanges([base], later, LIST_DAY, [GROUP], START, FOLLOW)


@pytest.mark.parametrize("day", [None, "2031-08-11"])
def test_a_second_retirement_makes_the_created_unit_unreliable(day):
    second = dict(GROUP, day=day, out=["U9"], **{"in": ["U8"]})
    for groups in ([GROUP, second], [second, GROUP]):
        assert assess(groups=iter(groups))["outcome"] == HELD
        assert assess(groups=[GROUP, dict(second, day=LIST_DAY)])["outcome"] == "renewed"


def test_undated_exchange_survives_continuity_filter_only_as_a_hold():
    from fsr.exchange import exchange_groups_from_exports

    records = [log_row("2031-09-23", "OTHER"), log_row("2031-09-24", "OTHER"),
               log_row(None, "UNIT U1 RETIRED BY SWAP"), log_row("", "UNIT U9 STARTED BY SWAP")]
    start = "2031-09-23"
    groups = exchange_groups_from_exports(iter([iter(records)]), DIALECT, start, "2031-09-24",
                                           limit=100, exported_on=iter([LIST_DAY]))
    result = classify_cohort_with_exchanges([BASE], [OLD, NEW], LIST_DAY, groups, start, FOLLOW)[0]
    assert result["outcome"] == HELD and result["snapshot_only"] == "not renewed"
    assert "no date" in result["exchange"]
    with pytest.raises(ValueError, match="not verified"):
        exchange_groups_from_exports([records], DIALECT, start, "2031-09-24", limit=100)


@pytest.mark.parametrize("reverse_bases", [False, True])
@pytest.mark.parametrize("reverse_rows", [False, True])
@pytest.mark.parametrize("reverse_groups", [False, True])
@pytest.mark.parametrize("as_of, mature", [(LIST_DAY, True), ("2031-08-18", False)])
def test_held_subscription_still_claims_its_snapshot_row(reverse_bases, reverse_rows,
                                                        reverse_groups, as_of, mature):
    # A moves to the row identified by B's VIN. B's separate exchange is unresolved.
    second = dict(OTHER, unit="U2")
    unresolved = {"day": "2031-08-12", "org": "ORG A", "out": ["U2"], "in": ["U7"]}
    bases = [BASE, second]
    rows = [OLD, NEW]
    groups = [GROUP, unresolved]
    if reverse_bases:
        bases.reverse()
    if reverse_rows:
        rows.reverse()
    if reverse_groups:
        groups.reverse()
    results = classify_cohort_with_exchanges(bases, rows, as_of, groups, START, FOLLOW)
    conflict = "multiple subscriptions claim the same later row"
    expected = f"pending: pairing ({conflict})"
    for base, result in zip(bases, results):
        assert result["snapshot_only"] == classify(base, rows, as_of)["outcome"]
        assert result["found_by"] == conflict
        assert conflict in result["flags"]
        assert "identity continued to the created unit" not in result["flags"]
        assert result["evidence"] == []
        assert result["observed"] == expected
        assert result["outcome"] == (expected if mature else "immature")


def test_a_single_subscription_can_claim_the_same_row_twice_without_a_conflict():
    result, = classify_cohort_with_exchanges([OTHER], [OLD, NEW], LIST_DAY, [], START, FOLLOW)
    assert result["snapshot_only"] == result["outcome"] == "renewed"


def test_an_unrelated_subscription_keeps_its_result_during_a_cross_route_conflict():
    third = dict(BASE, vin="VIN3", serial="SN3", unit="U3")
    rows = [OLD, NEW, dict(third, expiry="2032-08-20")]
    groups = [GROUP, {"day": "2031-08-12", "org": "ORG A", "out": ["U2"], "in": ["U7"]}]
    a, b, c = classify_cohort_with_exchanges(
        [BASE, dict(OTHER, unit="U2"), third], rows, LIST_DAY, groups, START, FOLLOW)
    assert a["outcome"] == b["outcome"]
    assert a["outcome"].startswith("pending: pairing")
    assert c["outcome"] == "renewed"
    assert c == classify_cohort_with_exchanges([third], rows, LIST_DAY, groups, START, FOLLOW)[0]


@pytest.mark.parametrize("status", ["inactive", "deleted"])
@pytest.mark.parametrize("returned", ["2031-08-08", DAY, "2031-08-18"])
@pytest.mark.parametrize("policy", ["hold", FOLLOW])
@pytest.mark.parametrize("same_device", [False, True])
def test_retired_device_return_is_context_and_cannot_substitute_for_identity(
        status, returned, policy, same_device):
    old = dict(OLD, returned=returned, status=status)
    new = NEW if same_device else dict(NEW, serial="SN8")
    rows = [old, new]
    result, = classify_cohort_with_exchanges([BASE], rows, LIST_DAY, [GROUP], START, policy)
    assert result == assess(later=rows, policy=policy)
    assert "return date on retired unit" in result["flags"]
    assert result["snapshot_only"] == classify(BASE, rows, LIST_DAY)["outcome"]
    expected = "renewed" if policy == FOLLOW and same_device else HELD
    assert result["outcome"] == expected
    if expected == HELD:
        assert "identity continued to the created unit" not in result["flags"]


def test_a_return_on_another_row_does_not_mark_the_retired_vehicle():
    unrelated = dict(OLD, unit="U4", vin="VIN4", returned=DAY)
    assert "return date on retired unit" not in assess(later=[OLD, NEW, unrelated])["flags"]


def test_a_return_flag_survives_a_competing_claim_without_confirming_a_transfer():
    a, b = classify_cohort_with_exchanges(
        [BASE, OTHER], [dict(OLD, returned="2031-08-18"), NEW], LIST_DAY, [GROUP], START, FOLLOW)
    assert a["outcome"] == b["outcome"]
    assert a["outcome"].startswith("pending: pairing")
    assert "return date on retired unit" in a["flags"]
    assert "return date on retired unit" not in b["flags"]
    assert "identity continued to the created unit" not in a["flags"]


def test_an_ambiguous_organisation_projection_cannot_prove_continuation():
    name = "ORG A (1) (7)"
    base = dict(BASE, org=name)
    group = dict(GROUP, org="ORG A (1)")
    later = [dict(OLD, org=name), dict(NEW, org=name), dict(OLD, vin="VIN8", unit="U8")]
    assert assess(base, later, [group])["outcome"] == HELD


@pytest.mark.parametrize("policy", ["hold", FOLLOW])
@pytest.mark.parametrize("disputed", [False, True])
@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("as_of", ["2031-09-10", "2031-09-20", LIST_DAY])
def test_competing_claims_are_independent_of_scoring_policy(policy, disputed, reverse, as_of):
    # B owns the VIN of A's destination. B matures one day after A.
    second = dict(OTHER, unit="U2", expiry="2031-08-21")
    third = dict(BASE, unit="U3", vin="VIN3", serial="SN3")
    bases = [BASE, second, third]
    rows = [dict(OLD, returned="2031-08-12"), NEW, dict(third, expiry="2032-08-20")]
    groups = [GROUP]
    if disputed:
        groups.append({"day": "2031-08-13", "org": "ORG A", "out": ["U9"], "in": ["U7"]})
    if reverse:
        bases.reverse()
        rows.reverse()
        groups.reverse()
    results = classify_cohort_with_exchanges(bases, rows, as_of, groups, START, policy)
    for base, result in zip(bases, results):
        snapshot = classify(base, rows, as_of)
        assert result["snapshot_only"] == snapshot["outcome"]
        if base is third:
            assert result == classify_cohort_with_exchanges([third], rows, as_of, groups, START, policy)[0]
            continue
        assert result["observed"].startswith("pending: pairing")
        assert result["outcome"] == (result["observed"] if snapshot["mature"] else "immature")
        assert result["evidence"] == []
        assert "identity continued to the created unit" not in result["flags"]
        assert ("return date on retired unit" in result["flags"]) == (base is BASE)


@pytest.mark.parametrize("change", [dict(serial="SN8"), dict(contract="2028-06-25")])
@pytest.mark.parametrize("policy", ["hold", FOLLOW])
def test_an_unproven_exchange_does_not_reserve_a_row(change, policy):
    rows = [OLD, dict(NEW, **change)]
    a, b = classify_cohort_with_exchanges([BASE, OTHER], rows, LIST_DAY, [GROUP], START, policy)
    assert a["outcome"] == HELD
    assert b["outcome"] == "renewed"


def test_an_uncontested_claim_does_not_authorise_following_under_hold():
    args = ([BASE], [OLD, NEW], LIST_DAY, [GROUP], START)
    held, = classify_cohort_with_exchanges(*args)
    followed, = classify_cohort_with_exchanges(*args, policy=FOLLOW)
    assert held["outcome"] == HELD
    assert followed["outcome"] == "renewed"
    assert held["snapshot_only"] == followed["snapshot_only"] == "not renewed"


def test_two_exchanges_claiming_one_disputed_destination_are_held_under_both_policies():
    second = dict(BASE, vin="VIN2", unit="U2")
    rows = [OLD, NEW, dict(OLD, vin="VIN2", unit="U2")]
    groups = [GROUP, dict(GROUP, day="2031-08-11", out=["U2"])]
    for policy in ("hold", FOLLOW):
        results = classify_cohort_with_exchanges([BASE, second], rows, LIST_DAY, groups, START, policy)
        assert all(r["outcome"].startswith("pending: pairing") for r in results)
