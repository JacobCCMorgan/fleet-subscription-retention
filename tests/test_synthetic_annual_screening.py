"""Synthetic calendar boundaries and public annual screening diagnostics."""
from datetime import date
from enum import IntEnum

import pytest

from fsr.retention.annual import Gate, Scenario, annual, annual_paths, gate, tenure
from fsr.retention.evidence import End, Ledger, Span, Term
from fsr.retention.exposure import Cause, Segment
from fsr.retention.synthetic_terms import story


def test_exported_scenario_labels_and_default_path():
    assert {mode.name: mode.value for mode in Scenario} == {
        "MAIN": "qualified proxies",
        "INDEPENDENT": "independent support only",
        "EARLY": "retirement as exit at lower endpoint",
        "LATE": "retirement as exit at upper endpoint",
    }
    sample = story()
    assert annual_paths(sample, 2035) == annual_paths(sample, 2035, Scenario.MAIN)
    assert annual(sample, 2035).scenario is Scenario.MAIN


def test_boolean_denominator_and_symbolic_year_are_rejected():
    class Period(IntEnum):
        CURRENT = 2035

    with pytest.raises(ValueError, match="inconsistent denominators"):
        Gate(0, 0, 0, False)
    with pytest.raises(ValueError, match="invalid screening request"):
        gate(story(), Period.CURRENT)
    with pytest.raises(ValueError, match="year outside the analysis range"):
        tenure(story(), Period.CURRENT)


def test_two_passing_years_clip_the_initial_span_only_at_the_window():
    start = date(2034, 12, 29)
    middle = date(2035, 1, 1)
    end = date(2036, 1, 2)
    early = Term("a", "red", start, (Span(start, middle),), End.RETURN, middle)
    later = Term("b", "green", start, (Span(middle, end),), End.RETURN, end)
    ledger = Ledger(end, (early, later))
    # A window beginning in 2035 can use existing support on New Year's Day.
    assert tenure(ledger, 2035) == (
        Segment("a", "red", 2, 3, Cause.RETURN),
        Segment("b", "green", 3, 369, Cause.RETURN),
    )
    # With 2034 withheld, only the new span starting on January 1 survives.
    assert tenure(ledger, 2034) == (Segment("b", "green", 3, 369, Cause.RETURN),)


def test_screen_and_disclosure_failures_are_both_retained():
    stop = date(2035, 1, 3)
    start = date(2034, 12, 31)
    only = Term("x", None, start, (Span(start, stop),), End.PROXY, expiry=stop)
    result = annual(Ledger(stop, (only,)), 2035)
    assert (result.size, result.organisations) == (1, 0)
    assert result.reasons == ("proxy share at least half", "fewer than five opening organisations")


def test_reentry_discards_old_support_even_when_new_evidence_follows():
    start = date(2034, 6, 1)
    stop = date(2035, 1, 8)
    spans = (Span(start, date(2035, 1, 2)), Span(date(2035, 1, 5), stop))
    renewed = Term("again", "lime", start, spans, End.RETURN, stop)
    assert tenure(Ledger(stop, (renewed,)), 2034) == (
        Segment("again", "lime", 218, 221, Cause.RETURN),
    )


def test_late_scenario_without_a_bracket_does_not_require_an_observation():
    sample = story()
    unknown = Term("unlocated", None, None, end=End.UNKNOWN)
    ledger = Ledger(sample.cutoff, (unknown,) + sample.terms)
    assert annual(ledger, 2035, Scenario.LATE) == annual(sample, 2035, Scenario.LATE)


def test_next_year_cannot_be_requested_on_december_31():
    ledger = Ledger(date(2035, 12, 31), ())
    with pytest.raises(ValueError, match="year outside the analysis range"):
        annual(ledger, 2036)
