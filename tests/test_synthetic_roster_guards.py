"""Synthetic checks on boundary schemas and the integrity of cutoff evidence."""

from dataclasses import FrozenInstanceError
from datetime import date, datetime

import pytest

from fsr.renewal import roster
from fsr.renewal.roster import Field, build_roster

DAY = date(2035, 6, 28)
MONTH = "2035-07"


def record(**changes):
    row = dict(key="a", org="Fleet A", status="active", current_generation=True,
               expiry="2035-07-01", unit="u", contract="2030-06-28")
    return {**row, **changes}


def test_minimum_excluded_record_and_complete_eligible_record():
    inactive = dict(key="b", org="Fleet B", status="inactive",
                    current_generation=True, expiry="2035-07-03")
    full = record(vin="v", serial="s", internal=False, test_name=False,
                  excluded_series=False, pilot=True)
    result = build_roster(DAY, MONTH, [inactive, full])
    assert result.excluded == (("b", "not_active"),)
    assert [m.key for m in result.members] == ["a"]
    # A field supported by downstream snapshots still cannot enter the roster.
    with pytest.raises(ValueError):
        build_roster(DAY, MONTH, [record(returned="2035-06-01")])


def test_cutoff_check_preserves_inputs_and_canonicalises_columns_and_exclusions():
    rows = [record(snapshot=DAY, key="z", internal=True), record(snapshot=DAY, test_name=True)]
    original = [row.copy() for row in rows]
    rebuilt = [dict(reversed(row.items())) for row in reversed(rows)]
    result = build_roster(DAY, MONTH, rows, truncated=rebuilt)
    assert rows == original
    assert result.excluded == (("a", "test_name"), ("z", "internal"))
    assert all(fields == tuple(sorted(fields)) for _, fields in result.trace)
    with pytest.raises(FrozenInstanceError):
        result.day = date(2035, 6, 29)
    with pytest.raises(FrozenInstanceError):
        dict(result.trace[0][1])["expiry"].available = date(2035, 6, 29)


def test_date_fields_reject_datetimes_before_comparison():
    instant = datetime(2035, 6, 28)
    for row in (record(snapshot=instant), record(unit=Field("u", "roster.unit", instant))):
        with pytest.raises(ValueError):
            build_roster(DAY, MONTH, [row])


def test_empty_truncation_and_nontext_month_are_not_valid():
    with pytest.raises(ValueError):
        build_roster(DAY, MONTH, [record()], truncated=[])
    with pytest.raises(ValueError):
        build_roster(DAY, None, [record()])


def test_validity_comes_from_metadata_even_on_a_false_valued_field():
    class Flagged(Field):
        def __bool__(self):
            return False

    contract = Flagged("2030-06-28", "roster.contract", DAY)
    assert build_roster(DAY, MONTH, [record(contract=contract)]).members[0].years == 5


@pytest.mark.parametrize("stage", ["parse", "anniversary"])
def test_internal_date_failures_must_not_be_reclassified_as_bad_business_dates(monkeypatch, stage):
    class CalendarFailure(date):
        def replace(self, **changes):
            raise RuntimeError("calendar unavailable")

    def parse(text):
        if text != "2030-06-28":
            return date.fromisoformat(text)
        if stage == "parse":
            raise RuntimeError("calendar unavailable")
        return CalendarFailure.fromisoformat(text)

    monkeypatch.setattr(roster, "_day", parse)
    with pytest.raises(RuntimeError, match="calendar unavailable"):
        build_roster(DAY, MONTH, [record()])
