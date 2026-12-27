"""Contract age continues to advance during unsupported days."""
from datetime import date, timedelta

import pytest

from fsr.retention.evidence import End, Span, Term
from fsr.retention.exposure import Cause, Segment, observed_years, segments

ZERO = date(2034, 12, 31)


def day(i):
    return ZERO + timedelta(days=i)


def term(*pairs, **kwargs):
    return Term("x", "a", ZERO, tuple(Span(day(a), day(b)) for a, b in pairs), **kwargs)


def test_gap_and_clock():
    t = term((0, 2), (5, 10), end=End.RETURN, closed=day(10))
    parts = segments(t)
    assert parts == (Segment("x", "a", 0, 2, Cause.GAP), Segment("x", "a", 5, 10, Cause.RETURN))
    assert sum(s.leave - s.enter for s in parts) == 7
    w = Span(day(1), day(8))
    assert segments(t, window=w)[1] == Segment("x", "a", 5, 8, Cause.CENSOR)
    assert segments(t, window=w, calendar=True)[1] == Segment("x", "a", 4, 7, Cause.CENSOR)
    assert segments(t, window=Span(day(2), day(5))) == ()


def test_adjacent_and_empty():
    assert segments(term((0, 2), (2, 2), (2, 3))) == segments(term((0, 3)))
    assert not segments(term((0, 0), end=End.RETURN, closed=ZERO))
    assert not segments(Term("x", None, None, end=End.RETURN, closed=ZERO))
    assert not segments(term((3, 3)))
    with pytest.raises(ValueError):
        term((0, 2), (1, 3))
    with pytest.raises(ValueError):
        term((3, 5), (0, 2))


@pytest.mark.parametrize("end", [End.RETURN, End.RETIREMENT, End.PROXY])
def test_cannot_attach_events_to_a_gap_or_a_point(end):
    opts = dict(expiry=day(5)) if end is End.PROXY else dict(closed=day(5))
    with pytest.raises(ValueError, match="unsupported"):
        segments(term((0, 2), (5, 5), end=end, **opts))


def test_remove_only_proxy_dependent_time():
    t = Term("x", "a", ZERO, (Span(ZERO, day(2)), Span(day(2), day(3), True)),
             End.PROXY, expiry=day(3))
    assert segments(t) == (Segment("x", "a", 0, 3, Cause.PROXY),)
    assert segments(t, include_proxy=False) == segments(term((0, 2)))
    assert not segments(Term("x", "a", ZERO, (Span(ZERO, day(3), True),),
                             End.PROXY, expiry=day(3)), include_proxy=False)


def test_skip_closed_year_and_require_new_support():
    t = term((0, 800), (810, 900), end=End.RETURN, closed=day(900))
    assert observed_years(t, frozenset({2035, 2037})) == (
        Segment("x", "a", 0, 365, Cause.GAP), Segment("x", "a", 810, 900, Cause.RETURN))
    assert observed_years(t, frozenset({2035, 2036, 2037})) == segments(t)
    assert observed_years(t, frozenset({2036}))[0] == Segment("x", "a", 365, 731, Cause.CENSOR)
    assert not observed_years(t, frozenset())
    proxy = Term("x", "a", ZERO, (Span(ZERO, day(800), True),), End.PROXY, expiry=day(800))
    assert observed_years(proxy, frozenset({2035}))[0].cause is Cause.CENSOR
    assert not observed_years(proxy, frozenset({2035}), include_proxy=False)


def test_retirement_without_an_exact_day():
    t = term((0, 3), (5, 9), end=End.RETIREMENT)
    assert segments(t)[-1].cause is Cause.RETIRED
    assert segments(t, window=Span(ZERO, day(6)))[-1].cause is Cause.CENSOR
    assert not segments(term(end=End.RETIREMENT))


@pytest.mark.parametrize("a,b", [(-1, 3), (0, 0), (2, 1), (True, 3), (1, 2.0)])
def test_bad_age(a, b):
    with pytest.raises((TypeError, ValueError)):
        Segment("x", "a", a, b, Cause.CENSOR)


def test_bad_window():
    with pytest.raises(ValueError):
        segments(term(), calendar=True)
    with pytest.raises(ValueError):
        segments(term(), window=Span(ZERO, day(2), True))
    with pytest.raises(TypeError):
        segments(term(), include_proxy=1)
    with pytest.raises(ValueError):
        observed_years(term(), frozenset({0}))
