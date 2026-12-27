"""Synthetic checks on the public types used by the observation clock."""
from datetime import date, timedelta

import pytest

from fsr.retention.evidence import End, Span, Term
from fsr.retention.exposure import Cause, Segment, observed_years, segments


def test_exit_and_censor_labels_are_distinct():
    assert [item.value for item in End] == [
        "no known exit", "observed return", "qualified expiry proxy",
        "administrative retirement", "unlocated closure", "unresolved status",
    ]
    assert [item.value for item in Cause] == [
        "return", "proxy", "assumed exit", "administrative censor", "last support",
        "interruption",
    ]


def test_day_and_identifier_checks_precede_comparison():
    class ImportedDate(date):
        pass

    first = date(2036, 5, 1)
    other = ImportedDate(2036, 5, 1)
    with pytest.raises(TypeError):
        Span(other, first)
    with pytest.raises(TypeError):
        Span(first, other)
    with pytest.raises(TypeError):
        Span(first, first).covers(other)
    with pytest.raises(TypeError):
        Term("term", None, first, end=End.RETURN, closed=other)
    with pytest.raises(ValueError):
        Term(b"bytes", None, first)
    with pytest.raises(ValueError):
        Segment("term", "", 0, 1, Cause.CENSOR)
    with pytest.raises(TypeError):
        Segment("term", None, 0, True, Cause.CENSOR)


def test_reporting_checks_do_not_coerce_years_or_proxy_options():
    class ImportedYear(int):
        pass

    row = Term("term", None, date(2036, 1, 1))
    with pytest.raises(ValueError, match="reporting years"):
        observed_years(row, frozenset({ImportedYear(2036)}))
    with pytest.raises(TypeError):
        observed_years(row, frozenset({2036}), include_proxy=0)
    with pytest.raises(TypeError):
        segments(row, calendar=1)


def test_point_at_last_representable_day_has_no_next_day():
    last = date.max
    start = last - timedelta(days=2)
    term = Term("end", "green", start, (Span(start, last), Span(last, last)))
    assert observed_years(term, frozenset({last.year})) == (
        Segment("end", "green", 0, 2, Cause.CENSOR),)


def test_duration_type_is_checked_before_range():
    with pytest.raises(TypeError):
        Segment("short", "gold", True, 1, Cause.RETURN)
