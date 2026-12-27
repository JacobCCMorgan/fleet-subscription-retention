"""Synthetic histories with a withheld year, valid exits and point observations."""
from dataclasses import replace
from datetime import date

import pytest

from fsr.retention.annual import annual, assign, gate, tenure
from fsr.retention.evidence import End, Ledger, Span, Term
from fsr.retention.exposure import Cause, Segment, observed_years, segments
from fsr.retention.synthetic_terms import story


ORIGIN = date(2033, 7, 1)
BOUNDARY = date(2034, 12, 31)
FIRST_DAY = date(2035, 1, 1)
FOURTH_DAY = date(2035, 1, 4)


def test_return_day_point_after_a_withheld_year_preserves_other_histories():
    sample = story()
    closed = Term("prior", "amber", ORIGIN, (Span(ORIGIN, FOURTH_DAY),),
                  End.RETURN, FOURTH_DAY)
    extra = replace(closed, spans=closed.spans + (Span(FOURTH_DAY, FOURTH_DAY),))
    plain = Ledger(sample.cutoff, sample.terms + (closed,))
    marked = Ledger(sample.cutoff, sample.terms + (extra,))
    assert gate(marked, 2034).stops and not gate(marked, 2035).stops
    assert annual(plain, 2035) == annual(marked, 2035)
    assert segments(closed) == segments(extra)
    # Starting in the passing year clips the existing history to that year.
    current = tenure(plain, 2035)
    assert current[-1] == Segment("prior", "amber", 548, 552, Cause.RETURN)
    assert tenure(marked, 2035) == current
    # Starting earlier requires fresh evidence. Neither version adds exposure.
    expected = tenure(sample, 2034)
    assert len(expected) == 11
    assert tenure(plain, 2034) == expected
    assert tenure(marked, 2034) == expected


@pytest.mark.parametrize("include_proxy", [False, True])
@pytest.mark.parametrize("reason", [End.RETURN, End.RETIREMENT, End.PROXY])
def test_multiple_withheld_years_do_not_convert_a_point_into_fresh_support(
        reason, include_proxy):
    previous = date(2032, 1, 1)
    dates = {"expiry": FOURTH_DAY} if reason is End.PROXY else {"closed": FOURTH_DAY}
    old = Term("prior", "amber", previous,
               (Span(previous, FOURTH_DAY), Span(FOURTH_DAY, FOURTH_DAY)), reason, **dates)
    # Two returns keep the proxy share below half.
    first = Term("first", "red", BOUNDARY, (Span(BOUNDARY, FIRST_DAY),),
                 End.RETURN, FIRST_DAY)
    second = Term("second", "blue", BOUNDARY, (Span(BOUNDARY, FOURTH_DAY),),
                  End.RETURN, FOURTH_DAY)
    ledger = Ledger(FOURTH_DAY, (first, old, second))
    assert all(gate(ledger, year).stops for year in (2032, 2033, 2034))
    assert gate(ledger, 2035).stops == ()
    assert tenure(ledger, 2032, include_proxy=include_proxy) == (
        Segment("first", "red", 0, 1, Cause.RETURN),
        Segment("second", "blue", 0, 4, Cause.RETURN),
    )


def test_point_on_previous_december_31_and_positive_new_year_day():
    old = Term("past", "a", ORIGIN, (Span(ORIGIN, BOUNDARY), Span(BOUNDARY, BOUNDARY)),
               End.RETURN, BOUNDARY)
    proxy = Term("proxy", "b", ORIGIN, (Span(ORIGIN, BOUNDARY),),
                 End.PROXY, expiry=BOUNDARY)
    fresh = replace(old, key="renewed", spans=(Span(ORIGIN, date(2034, 12, 5)),
                                             Span(BOUNDARY, FIRST_DAY),
                                             Span(FIRST_DAY, FIRST_DAY)), closed=FIRST_DAY)
    ledger = Ledger(FIRST_DAY, (old, proxy, fresh))
    assert gate(ledger, 2034).stops == ("proxy share at least half",)
    assert tenure(ledger, 2034) == (Segment("renewed", "a", 548, 549, Cause.RETURN),)


def test_positive_spans_reenter_after_the_first_day_and_across_later_years():
    later = date(2036, 1, 3)
    middle = date(2035, 1, 8)
    close = Term("early", "red", BOUNDARY, (Span(BOUNDARY, FOURTH_DAY),),
                 End.RETURN, FOURTH_DAY)
    new = Term("later", "blue", BOUNDARY, (Span(FOURTH_DAY, middle),
                                          Span(date(2036, 1, 1), later)),
               End.RETURN, later)
    assert tenure(Ledger(later, (close, new)), 2034) == (
        Segment("early", "red", 0, 4, Cause.RETURN),
        Segment("later", "blue", 4, 8, Cause.GAP),
        Segment("later", "blue", 366, 368, Cause.RETURN),
    )


def test_status_point_affects_screening_but_cannot_validate_a_later_return():
    known = Term("schedule", None, ORIGIN, (Span(FIRST_DAY, FIRST_DAY),), expiry=FOURTH_DAY)
    assert assign(replace(known, spans=())).unknown
    assert not assign(known).unknown
    assert segments(known) == ()
    bad = replace(known, end=End.RETURN, closed=FIRST_DAY)
    with pytest.raises(ValueError, match="unsupported endpoint"):
        tenure(Ledger(FOURTH_DAY, (bad,)), 2034)


@pytest.mark.parametrize("end", [End.PROXY, End.RETURN])
def test_disputed_date_keeps_the_count_but_excludes_the_path(end):
    dates = {"expiry": FOURTH_DAY} if end is End.PROXY else {"closed": FOURTH_DAY}
    term = Term("review", None, BOUNDARY, (Span(BOUNDARY, FOURTH_DAY),), end,
                date_disputed=True, **dates)
    assignment = assign(term)
    assert assignment.ordinary and assignment.unknown and assignment.year == 2035
    assert assignment.proxy == (end is End.PROXY)
    assert Ledger(FOURTH_DAY, (term,)).opening(2035) == ()
    assert observed_years(term, frozenset({2035})) == ()
    with pytest.raises(ValueError, match="date disputes"):
        replace(term, date_disputed=1)


def test_proxy_option_changes_the_duration_but_does_not_rescreen():
    sample = story()
    full = tenure(sample, 2035)
    independent = tenure(sample, 2035, include_proxy=False)
    assert full == tenure(sample, 2035, include_proxy=True)
    assert full[1] == Segment("b", "indigo", 0, 4, Cause.PROXY)
    assert independent[1] == Segment("b", "indigo", 0, 3, Cause.CENSOR)
    assert independent[:1] + independent[2:] == full[:1] + full[2:]
