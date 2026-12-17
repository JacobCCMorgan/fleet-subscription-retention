"""Synthetic checks for the boundary between input validation and classification."""
from datetime import date, timedelta
from itertools import product

import pytest

from conftest import LIST_DAY, make_row
from fsr import rules, scoring


@pytest.mark.parametrize("key", ["org", "unit", "serial", "vin"])
@pytest.mark.parametrize("invalid", ["  ", " x", "x\t", 0, False])
def test_refuse_unsafe_identity_fields(key, invalid):
    bad = make_row(**{key: invalid})
    with pytest.raises(ValueError):
        rules.classify(bad, [make_row()], LIST_DAY)
    with pytest.raises(ValueError):
        rules.classify(make_row(), [bad], LIST_DAY)


@pytest.mark.parametrize("unknown", [True, False, 1.1, 0.5, "2", None])
def test_unknown_requires_a_count(unknown):
    with pytest.raises(ValueError):
        scoring.organisation_still_possible(["renewed"], unknown)


def test_possible_outcomes_match_all_small_completions():
    options = ("renewed", "not renewed", "pending: unpaid")
    for n in range(5):
        for known in product(options, repeat=n):
            for unknown in range(5):
                if n + unknown:
                    expected = {scoring.organisation(known + tail) for tail in product(options, repeat=unknown)}
                    assert scoring.organisation_still_possible(iter(known), unknown) == expected


def test_wrong_month_must_not_accelerate_the_cutoff():
    base = make_row(expiry="2031-11-25")
    lists = {"2031-12-27": [make_row(expiry="2032-11-25")]}
    assert scoring.score_month(base, lists, "2031-11") == (None, None)
    with pytest.raises(ValueError):
        scoring.score_month(base, lists, "2031-10")


@pytest.mark.parametrize("bad", ["2031-8", "203108", "2031-13", "2031-W5", None])
def test_no_snapshot_does_not_bypass_validation(bad):
    with pytest.raises(ValueError):
        scoring.first_complete_list(bad, [])


@pytest.mark.parametrize("bad", ["20310930", "2031-W39-2", "2031-02-29", "2031-09-30 ", None])
def test_dates_have_only_one_representation(bad):
    with pytest.raises(ValueError):
        rules.covered_through(bad)


@pytest.mark.parametrize("change", [
    {"status": "unknown"}, {"status": False}, {"returned": "yesterday"},
    {"current_generation": 0}, {"contract": "20310101"}, {"expiry": "2031-02-29"},
])
def test_bad_values_are_never_scored(change):
    with pytest.raises(ValueError):
        rules.classify(make_row(), [make_row(**change)], LIST_DAY)


def test_a_missing_status_column_is_not_an_explicitly_blank_status():
    row = make_row()
    del row["status"]
    with pytest.raises(ValueError):
        rules.classify(make_row(), [row], LIST_DAY)


@pytest.mark.parametrize("expiry", ["", None, "2031-08-19"])
def test_hold_missing_or_reduced_expiry_on_an_active_row(expiry):
    result = rules.classify(make_row(), [make_row(expiry=expiry, serial=None)], LIST_DAY)
    assert result["outcome"].startswith("pending:")
    assert not result["flags"]


@pytest.mark.parametrize("days,outcome", [(1, "extended"), (299, "extended"), (300, "renewed")])
def test_renewal_threshold(days, outcome):
    expiry = (date(2031, 8, 20) + timedelta(days=days)).isoformat()
    assert rules.classify(make_row(), [make_row(expiry=expiry)], LIST_DAY)["outcome"] == outcome


def test_later_revisions_do_not_change_a_mature_month():
    snapshots = {"2031-10-09": [make_row(status="deleted")], "2031-10-01": [make_row(expiry="2032-08-20")]}
    day, result = scoring.score_month(make_row(), snapshots, "2031-08")
    assert (day, result["outcome"]) == ("2031-10-01", "renewed")


def test_one_shot_snapshots_cannot_lose_matches_on_reuse():
    rows = [make_row(expiry="2032-08-20"), make_row(vin="VIN2", expiry="2032-08-20")]
    stream = iter(rows)
    with pytest.raises(ValueError, match="reusable"):
        scoring.score_month(make_row(), {"2031-10-01": stream}, "2031-08")
    assert list(stream) == rows
    for vin in ("VIN1", "VIN2"):
        day, result = scoring.score_month(make_row(vin=vin), {"2031-10-01": tuple(rows)}, "2031-08")
        assert (day, result["outcome"]) == ("2031-10-01", "renewed")


def test_a_misnamed_vehicle_field_must_not_enable_unit_fallback():
    base = make_row()
    base["fictional_identifier"] = base.pop("vin")
    with pytest.raises(ValueError, match="schema"):
        rules.classify(base, [make_row(vin="VIN2", expiry="2032-08-20")], LIST_DAY)


@pytest.mark.parametrize("side", ["base", "later"])
@pytest.mark.parametrize("key", ["vin", "org", "unit", "serial"])
@pytest.mark.parametrize("value", ["N/A", "n/a", "Unknown", "null", "--", "?"])
def test_placeholder_keys_cannot_create_a_renewal(side, key, value):
    base, later = make_row(), make_row(expiry="2032-08-20")
    (base if side == "base" else later)[key] = value
    with pytest.raises(ValueError, match="placeholder"):
        rules.classify(base, [later], LIST_DAY)


@pytest.mark.parametrize("field", ["unit", "serial"])
def test_absent_vehicle_id_is_distinct_from_a_different_id(field):
    changes = {} if field == "unit" else {"unit": "U2"}
    later = make_row(vin="", **changes)
    result = rules.classify(make_row(), [later], LIST_DAY)
    assert result["outcome"].startswith("pending: pairing")
    assert "no VIN" in result["found_by"]
    assert "another VIN" not in result["found_by"]
    assert "the later row has no VIN" in result["evidence"]


def test_missing_and_changed_candidates_are_described_together():
    rows = [make_row(vin=None), make_row(vin="VIN2")]
    for order in (rows, rows[::-1]):
        result = rules.classify(make_row(), order, LIST_DAY)
        assert result["outcome"].startswith("pending: pairing")
        assert "missing or different VINs" in result["found_by"]


def test_return_date_flags_a_long_renewal_without_changing_precedence():
    expiry = (date(2031, 8, 20) + timedelta(days=300)).isoformat()
    row = make_row(expiry=expiry, returned="2031-08-19")
    result = rules.classify(make_row(), [row], LIST_DAY)
    assert result["outcome"] == "renewed"
    assert result["flags"] == ["return date present"]
    row["status"] = "unpaid"
    assert rules.classify(make_row(), [row], LIST_DAY)["outcome"] == "pending: unpaid"
