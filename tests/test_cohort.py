"""Synthetic end-to-end checks on monthly denominators and pairing conflicts."""
import pytest

from conftest import make_row
from fsr.cohort import score_cohort
from fsr.scoring import UNDECIDED

MONTH = "2031-08"
DAY = "2031-10-01"
A = make_row()
B = make_row(org="ORG B")
RENEWED = make_row(expiry="2032-08-20")


def test_a_month_waits_even_if_the_first_row_matured():
    assert score_cohort(MONTH, [A], {"2031-09-30": [RENEWED]}) is None


def test_conflicting_claims_are_held_for_both_rows_regardless_of_order():
    for cohort in ([A, make_row(vin="")], [make_row(vin=""), A]):
        result = score_cohort(MONTH, cohort, {DAY: [RENEWED]})
        assert result["subscriptions"] == {"pending": 2}
        assert result["organisations"] == {UNDECIDED: 1}
        assert all("multiple subscriptions" in row["found_by"] for row in result["details"])


def test_one_to_many_is_also_held():
    result = score_cohort(MONTH, [A], {DAY: [RENEWED, A]})
    assert result["subscriptions"] == {"pending": 1}
    assert result["organisations"] == {UNDECIDED: 1}


def test_unmatched_rows_stay_in_the_denominator_and_do_not_cross_organisations():
    result = score_cohort(MONTH, [A, B], {DAY: [RENEWED]})
    assert result["subscriptions"] == {"renewed": 1, "pending": 1}
    assert result["organisations"] == {"all renewed": 1, UNDECIDED: 1}
    assert len(result["details"]) == 2
    assert "ORG A" not in str(result)
    assert "ORG B" not in str(result)


def test_a_later_change_does_not_overwrite_the_selected_snapshot():
    result = score_cohort(MONTH, [A], {"2031-10-02": [make_row(status="deleted")], DAY: [RENEWED]})
    assert result["snapshot"] == DAY
    assert result["subscriptions"] == {"renewed": 1}


@pytest.mark.parametrize("cohort", [
    [], [A, A], [A, make_row(unit="U2")], [make_row(org="")],
    [make_row(vin="", unit=None, serial=None)], [A, make_row(vin="V2", expiry="2031-09-01")],
])
def test_invalid_cohorts_fail_before_the_cutoff(cohort):
    with pytest.raises(ValueError):
        score_cohort(MONTH, cohort, {})


@pytest.mark.parametrize("bad", [[], None, iter([RENEWED]), [make_row(org="")], [{"org": "X"}]])
def test_an_invalid_selected_snapshot_is_not_replaced_with_a_later_one(bad):
    with pytest.raises(ValueError):
        score_cohort(MONTH, [A], {DAY: bad, "2031-11-01": [RENEWED]})


@pytest.mark.parametrize("side", ["base", "later"])
def test_reversed_contract_dates_cannot_look_like_a_renewal(side):
    base, later = dict(A), dict(RENEWED)
    (base if side == "base" else later)["contract"] = "2032-08-21"
    with pytest.raises(ValueError, match="contract"):
        score_cohort(MONTH, [base], {DAY: [later]})


@pytest.mark.parametrize("contract", ["2031-08-19", "2031-08-20", "", None])
def test_contract_may_be_earlier_equal_or_absent(contract):
    result = score_cohort(MONTH, [dict(A, contract=contract)], {DAY: [RENEWED]})
    assert result["subscriptions"] == {"renewed": 1}


def test_expected_date_checks_the_first_snapshot_without_overriding_it():
    later = "2031-10-09"
    snapshots = {later: [make_row(status="deleted")], DAY: [RENEWED]}
    result = score_cohort(MONTH, [A], snapshots, expected_snapshot=DAY)
    assert result == score_cohort(MONTH, [A], snapshots)
    assert result["subscriptions"] == {"renewed": 1}
    with pytest.raises(ValueError, match="expected"):
        score_cohort(MONTH, [A], snapshots, expected_snapshot=later)
    with pytest.raises(ValueError, match="expected"):
        score_cohort(MONTH, [A], {later: snapshots[later]}, expected_snapshot=DAY)
    with pytest.raises(ValueError, match="expected"):
        score_cohort(MONTH, [A], {}, expected_snapshot=DAY)
    with pytest.raises(ValueError):
        score_cohort(MONTH, [A], snapshots, expected_snapshot="20311001")
