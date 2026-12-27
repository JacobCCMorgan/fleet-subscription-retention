"""Synthetic examples of decisions at the screening and observation boundaries."""

from dataclasses import replace
from datetime import date, timedelta

import pytest

from fsr.retention.annual import Gate, Scenario, annual, annual_paths, assign, gate, tenure
from fsr.retention.evidence import End, Ledger, Span, Term
from fsr.retention.exposure import Cause, Segment, observed_years, segments
from fsr.retention.risk import risk_table


YEAR = 2031
START = date(2030, 12, 31)
HORIZON = date(YEAR, 1, 10)
RETURN_DAY = date(YEAR, 1, 3)
RETURN = Term("returned", "blue", START, (Span(START, RETURN_DAY),), End.RETURN, RETURN_DAY)


def ongoing(through):
    return tuple(Term(key, key, START, (Span(START, through),))
                 for key in ("a", "b", "c", "d", "e"))


def test_supported_status_differs_from_an_unknown_assignment():
    for status, dates in ((End.UNKNOWN, {"expiry": HORIZON}),
                          (End.CONFLICT, {"closed": HORIZON})):
        terms = tuple(Term(k, k, START, (Span(START, RETURN_DAY),), status, **dates)
                      for k in ("first", "second"))
        supported = Ledger(HORIZON, (RETURN, *terms))
        bare = Ledger(HORIZON, (RETURN, *(replace(t, spans=()) for t in terms)))
        assert gate(supported, YEAR) == Gate(proxies=0, ordinary=1, unknown=0, assigned=3)
        assert gate(bare, YEAR).stops == ("unknown share above half",)


def test_earlier_observation_supports_a_later_scheduled_year():
    signed = date(2029, 5, 1)
    term = Term("earlier", "green", signed, (Span(signed, date(2029, 6, 1)),),
                expiry=HORIZON)
    row = assign(term)
    assert (row.year, row.source, row.unknown) == (YEAR, "schedule", False)
    assert assign(replace(term, spans=())).unknown


def test_qualified_proxy_needs_no_separate_observation_for_screening():
    proxy = Term("due", "grey", START, (Span(START, HORIZON, proxy_only=True),),
                 End.PROXY, expiry=HORIZON)
    same_day = replace(proxy, key="immediate", start=HORIZON, spans=())
    assert gate(Ledger(HORIZON, (proxy, same_day)), YEAR) == Gate(2, 2, 0, 2)
    for term in (proxy, same_day):
        assert not assign(term).unknown


def test_same_day_retirement_needs_evidence_of_status():
    term = Term("retired", "gold", RETURN_DAY, (), End.RETIREMENT,
                closed=RETURN_DAY, expiry=HORIZON)
    assert assign(term).unknown
    point = replace(term, spans=(Span(RETURN_DAY, RETURN_DAY),))
    assert not assign(point).unknown
    assert segments(point) == ()


def test_a_future_schedule_counts_only_towards_the_year_screen():
    term = Term("planned", "red", START, (Span(START, HORIZON),),
                expiry=date(YEAR, 12, 31))
    ledger = Ledger(HORIZON, (RETURN, term))
    assert gate(ledger, YEAR) == Gate(0, 1, 0, 2)
    assert gate(ledger, YEAR, omit_schedule=True) == Gate(0, 1, 0, 1)
    assert segments(term)[0].cause is Cause.CENSOR


def test_schedule_audit_cannot_admit_a_withheld_year_to_tenure():
    unsupported = tuple(Term(k, k, START, expiry=HORIZON) for k in ("x", "y"))
    ledger = Ledger(HORIZON, (RETURN, *unsupported))
    assert gate(ledger, YEAR).stops == ("unknown share above half",)
    assert gate(ledger, YEAR, omit_schedule=True).stops == ()
    assert tenure(ledger, YEAR) == ()


def test_removing_proxy_time_preserves_the_original_year_screen():
    proxy = Term("due", "grey", START, (Span(START, HORIZON, proxy_only=True),),
                 End.PROXY, expiry=HORIZON)
    ledger = Ledger(HORIZON, (RETURN, proxy))
    assert gate(ledger, YEAR).stops == ("proxy share at least half",)
    assert tenure(ledger, YEAR, include_proxy=False) == ()
    assert tenure(Ledger(HORIZON, (RETURN,)), YEAR, include_proxy=False) == segments(RETURN)


def test_a_fresh_span_can_touch_the_end_of_a_withheld_year():
    signed = date(2029, 12, 31)
    term = Term("resumed", "red", signed, (Span(signed, START), Span(START, HORIZON)))
    expected = Segment("resumed", "red", 365, 375, Cause.CENSOR)
    years = frozenset({2029, YEAR})
    assert observed_years(term, years) == (expected,)
    assert observed_years(replace(term, spans=(Span(signed, HORIZON),)), years) == ()
    ledger = Ledger(HORIZON, (term, RETURN))
    assert gate(ledger, 2030).stops and not gate(ledger, YEAR).stops
    assert tenure(ledger, 2030) == (expected, *segments(RETURN))


def test_opening_membership_requires_support_on_january_first():
    signed = date(2030, 7, 1)
    old = Term("old", "grey", signed, (Span(signed, START),))
    current = replace(old, key="current", spans=(Span(signed, date(YEAR, 1, 1)),))
    assert Ledger(HORIZON, (old, current)).opening(YEAR) == (current,)


def test_a_disputed_date_excludes_the_term_even_in_earlier_years():
    signed = date(2029, 12, 31)
    term = replace(RETURN, start=signed, spans=(Span(signed, RETURN_DAY),),
                   date_disputed=True)
    ledger = Ledger(HORIZON, (term,))
    assert ledger.opening(2030) == ledger.opening(YEAR) == ()
    assert segments(term, window=Span(signed, START), calendar=True) == ()


def test_undated_retirement_at_the_horizon_keeps_its_cause():
    term = Term("retired", "gold", START, (Span(START, HORIZON),), End.RETIREMENT)
    row = annual(Ledger(HORIZON, (RETURN, *ongoing(HORIZON), term)), YEAR)
    assert (row.retired, row.followed, row.early_censors, row.coverage) == (1, 5, 0, 7)


def test_an_isolated_point_cannot_extend_follow_up_to_the_horizon():
    term = Term("gap", "green", START, (Span(START, RETURN_DAY), Span(HORIZON, HORIZON)))
    row = annual(Ledger(HORIZON, (RETURN, *ongoing(HORIZON), term)), YEAR)
    assert (row.followed, row.early_censors, row.coverage, row.strict_coverage) == (5, 1, 6, 6)


def test_proxy_time_through_year_end_differs_from_a_proxy_exit():
    year_end = date(YEAR, 12, 31)
    due = year_end + timedelta(days=3)
    term = Term("later", "red", START,
                (Span(START, HORIZON), Span(HORIZON, due, proxy_only=True)),
                End.PROXY, expiry=due)
    ledger = Ledger(due, (RETURN, *ongoing(year_end), term))
    main = annual(ledger, YEAR)
    independent = annual(ledger, YEAR, Scenario.INDEPENDENT)
    assert (main.proxies, main.followed, main.strict_coverage) == (0, 6, 7)
    assert (independent.followed, independent.early_censors, independent.strict_coverage) == (5, 1, 6)


def test_zero_survival_has_no_support_beyond_the_last_return():
    exits = [Segment(t.key, t.org, 0, 3, Cause.RETURN) for t in ongoing(HORIZON)]
    rows = {r.day: r for r in risk_table(exits, [3, 4])}
    assert rows[3].survival == 0 and rows[3].reason is None
    assert (rows[4].survival, rows[4].reason) == (None, "unsupported tail")


def test_failed_draws_withhold_only_the_affected_horizon():
    pytest.importorskip("numpy")
    from fsr.retention.bootstrap import intervals

    # Every draw covers day one. A draw of short histories alone misses day four.
    paths = [Segment(str(i), str(i), 0, 4 if i < 5 else 2, Cause.CENSOR)
             for i in range(15)]
    limits = intervals({"plan": paths}, [1, 4], seed=81, repeats=2000)["plan"]
    early, late = limits[1], limits[4]
    assert (early.valid, early.lower, early.upper, early.failures) == (2000, 1, 1, ())
    assert 0 < late.valid < 2000
    assert late.failures == (("unsupported tail", 2000 - late.valid),)
    assert late.lower is late.upper is None


def test_clipping_cannot_conceal_an_unsupported_return():
    invalid = replace(RETURN, closed=HORIZON)
    window = Span(START, RETURN_DAY)
    for calendar in (True, False):
        with pytest.raises(ValueError, match="unsupported endpoint"):
            segments(invalid, window=window, calendar=calendar)


def test_out_of_range_dates_are_quarantined_before_endpoint_validation():
    outside = replace(RETURN, key="outside", start=date(1999, 12, 31), spans=())
    assert assign(outside).source == "quarantine"
    eligible = (RETURN, *ongoing(HORIZON))
    baseline = annual(Ledger(HORIZON, eligible), YEAR)
    assert annual(Ledger(HORIZON, (*eligible, outside)), YEAR) == baseline


def test_withheld_paths_stop_before_the_late_retirement_check():
    signed = date(2030, 3, 1)
    last = date(2030, 12, 1)
    term = Term("bracket", "gold", signed, (Span(signed, last),),
                End.RETIREMENT, retirement_by=RETURN_DAY)
    ledger = Ledger(HORIZON, (term,))
    assert gate(ledger, YEAR).stops
    assert annual_paths(ledger, YEAR, Scenario.LATE) == ()
    with pytest.raises(ValueError, match="straddles"):
        annual(ledger, YEAR, Scenario.LATE)
