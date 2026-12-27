"""Synthetic histories at the edges of observation windows."""
from dataclasses import FrozenInstanceError, replace
from datetime import date, datetime, timedelta

import pytest

from fsr.retention.evidence import End, Ledger, Span, Term
from fsr.retention.exposure import Cause, Segment, observed_years, segments


def day(offset):
    return date(2035, 12, 31) + timedelta(days=offset)


def period(left, right):
    return Span(day(left), day(right))


def expected(left, right, cause):
    return Segment("gold", "east", left, right, cause)


def test_evidence_and_derived_segments_stay_fixed_after_validation():
    span = period(0, 1)
    term = Term("gold", "east", day(0), (span,))
    ledger = Ledger(day(1), (term,))
    part, = segments(term)
    with pytest.raises(FrozenInstanceError):
        span.through = day(2)
    with pytest.raises(FrozenInstanceError):
        term.org = "west"
    with pytest.raises(FrozenInstanceError):
        ledger.terms = ()
    with pytest.raises(FrozenInstanceError):
        part.leave = 2


def test_business_dates_and_term_order_are_checked_before_clipping():
    with pytest.raises(TypeError):
        Ledger(datetime(2036, 1, 1, 12), ())
    with pytest.raises(TypeError):
        Ledger(day(0), ("gold",))
    with pytest.raises(ValueError):
        Term("gold", None, day(2), end=End.RETURN, closed=day(1))
    with pytest.raises(ValueError):
        Term("gold", None, day(2), end=End.PROXY, expiry=day(1))
    same_day = Term("gold", None, day(2), end=End.RETURN, closed=day(2))
    assert segments(same_day) == ()
    unsupported = Term("gold", "east", day(0), (period(1, 1),), End.RETURN, day(1))
    with pytest.raises(ValueError, match="unsupported endpoint"):
        observed_years(unsupported, frozenset({2037}))


def test_segment_identity_and_clock_contract():
    part = expected(0, 1, Cause.CENSOR)
    for change in (dict(key=""), dict(org="east "), dict(cause="return")):
        with pytest.raises(ValueError):
            replace(part, **change)
    assert replace(part, org=None).org is None
    term = Term("gold", None, day(0))
    with pytest.raises(ValueError):
        segments(term, window=(day(0), day(1)))
    with pytest.raises(TypeError):
        segments(term, window=period(0, 1), calendar=1)
    for invalid in (1, 10000, 2036.0):
        with pytest.raises(ValueError):
            observed_years(term, frozenset({invalid}))


def test_one_missing_day_splits_runs_and_only_neighbours_merge():
    spans = (period(0, 3), period(4, 5), period(5, 9), period(11, 12))
    term = Term("gold", "east", day(0), spans, End.RETURN, day(12))
    assert segments(term) == (
        expected(0, 3, Cause.GAP),
        expected(4, 9, Cause.GAP),
        expected(11, 12, Cause.RETURN),
    )
    assert segments(term, window=period(1, 10), calendar=True) == (
        expected(0, 2, Cause.GAP),
        expected(3, 8, Cause.CENSOR),
    )


def test_an_independently_supported_day_can_outlive_the_proxy_event():
    proxy = Term("gold", "east", day(0), (period(0, 2),), End.PROXY, expiry=day(2))
    disputed = replace(proxy, end=End.CONFLICT, closed=day(2), expiry=None)
    censored = (expected(0, 2, Cause.CENSOR),)
    assert segments(proxy) == (expected(0, 2, Cause.PROXY),)
    assert segments(proxy, include_proxy=False) == censored
    assert segments(disputed) == segments(disputed, include_proxy=False) == censored


def test_retirement_requires_the_last_supported_block():
    term = Term("gold", "east", day(0), (period(0, 2), period(6, 8)), End.RETIREMENT)
    for history in (term, replace(term, closed=day(8))):
        assert segments(history, window=period(0, 5)) == (expected(0, 2, Cause.CENSOR),)
        assert segments(history)[-1] == expected(6, 8, Cause.RETIRED)
    trailing_point = replace(term, spans=term.spans + (period(10, 10),))
    assert segments(trailing_point) == segments(term)


def test_a_single_day_counts_and_the_calendar_stops_before_an_excluded_year():
    term = Term("gold", "east", day(0), (period(0, 1),))
    assert observed_years(term, frozenset({2036})) == (expected(0, 1, Cause.CENSOR),)
    long = replace(term, spans=(period(0, 900),))
    # A leap year and a common year provide exactly 731 consecutive days.
    assert observed_years(long, frozenset({2036, 2037})) == (expected(0, 731, Cause.CENSOR),)


def test_internal_withholding_and_the_start_of_the_window_are_different():
    term = Term("gold", "east", day(0), (period(2, 370),))
    interrupted = frozenset({2035, 2037})
    assert observed_years(term, interrupted) == ()
    supported = (expected(366, 370, Cause.CENSOR),)
    assert observed_years(term, frozenset({2037})) == supported
    fresh = replace(term, spans=(period(2, 300), period(366, 370)))
    assert observed_years(fresh, interrupted) == supported


def test_validation_reaches_every_record_and_both_span_boundaries():
    term = Term("active", "east", day(0), (period(0, 1),))
    with pytest.raises(TypeError):
        Ledger(day(2), (term, "invalid"))
    for late in (Term("future", None, day(3)),
                 Term("updated", None, day(0), (period(0, 1), period(1, 3)))):
        with pytest.raises(ValueError, match="cutoff"):
            Ledger(day(2), (term, late))
    for value in (False, "", 0):
        with pytest.raises(TypeError):
            replace(term, start=value, spans=())
    with pytest.raises(TypeError):
        Term("none", None, day(0), end=End.RETURN, closed="tomorrow")
    with pytest.raises(ValueError):
        Term("blank", None, None, (period(0, 1),))
    with pytest.raises(TypeError):
        Span(datetime(2035, 1, 1), datetime(2035, 1, 2))
    for bounds in ((0, 1), (day(0), None)):
        with pytest.raises(TypeError):
            Span(*bounds)
    with pytest.raises(TypeError):
        period(0, 1).covers(1)
    assert period(0, 1).covers(date.max) is False
    assert Ledger(date.max, ()).terms == ()


def test_points_do_not_hide_a_later_opening_or_add_exposure():
    base = Term("active", "east", day(-5), (period(-5, -4), period(0, 0), period(0, 2)))
    other = replace(base, key="other")
    assert Ledger(day(3), (base, other)).opening(2036) == (base, other)
    assert observed_years(base, frozenset({2036})) == (
        Segment("active", "east", 5, 7, Cause.CENSOR),)
    assert observed_years(base, frozenset({2, 9999})) == ()
    for years in ((2036, 10000), (2036, 2037.5)):
        with pytest.raises(ValueError, match="reporting years"):
            observed_years(base, frozenset(years))
    assert segments(Term("undated", None, None)) == ()
    with pytest.raises(ValueError):
        segments(Term("undated", None, None), window=Span(day(0), day(1), True))
    conflict = Term("unresolved", None, day(0), end=End.CONFLICT, closed=day(2))
    assert segments(conflict) == ()
