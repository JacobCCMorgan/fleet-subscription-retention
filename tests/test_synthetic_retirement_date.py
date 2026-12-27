"""Synthetic date validation for unlocated administrative exits."""
from datetime import date

import pytest

from fsr.retention.evidence import End, Span, Term


def test_retirement_upper_day_obeys_the_same_calendar_contract():
    class ImportedDate(date):
        pass

    start = date(2035, 6, 1)
    span = Span(start, date(2035, 6, 2))
    with pytest.raises(TypeError):
        Term("retiring", None, start, (span,), End.RETIREMENT,
             retirement_by=ImportedDate(2035, 6, 3))


def test_dispute_filter_follows_schema_validation_and_precedes_year_selection():
    from fsr.retention.exposure import observed_years

    start = date(2035, 6, 1)
    with pytest.raises(TypeError):
        Term("bad", None, start, end="RETURN", closed=start, date_disputed=True)
    held = Term("held", None, start, end=End.RETURN, closed=start, date_disputed=True)
    # A disputed exit never reaches the reporting-year selector.
    assert observed_years(held, frozenset({0})) == ()
