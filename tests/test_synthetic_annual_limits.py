"""Synthetic edge cases for opening membership, eligibility and event accounting."""
from dataclasses import FrozenInstanceError, replace
from datetime import date, timedelta

import pytest

from fsr.retention.annual import Assignment, Gate, Scenario, annual, annual_paths, assign, gate, tenure
from fsr.retention.evidence import End, Ledger, Span, Term
from fsr.retention.exposure import Cause, Segment
from fsr.retention.synthetic_terms import story


OPEN = date(2034, 12, 31)


def day(n):
    return OPEN + timedelta(days=n)


def test_screening_decisions_and_results_are_immutable():
    ledger = story()
    for result, field in [(assign(ledger.terms[0]), "year"), (gate(ledger, 2035), "ordinary"),
                          (annual(ledger, 2035), "coverage")]:
        with pytest.raises(FrozenInstanceError):
            setattr(result, field, 0)


@pytest.mark.parametrize("year", [2000, 2040])
def test_reporting_limits_include_both_endpoint_years(year):
    stop = date(year, 12, 31)
    planned = Term("plan", None, None, expiry=stop)
    ledger = Ledger(stop, (planned,))
    assert assign(planned) == Assignment("plan", year, "schedule", False, False, True)
    assert gate(ledger, year) == Gate(0, 0, 1, 1)
    assert annual(ledger, year).reasons == (
        "no ordinary exits", "unknown share above half", "empty opening group")
    assert annual_paths(ledger, year) == ()
    assert tenure(ledger, year) == ()


@pytest.mark.parametrize("year", [1999, 2041])
def test_assignment_quarantines_dates_that_the_screen_cannot_request(year):
    ledger = Ledger(date(2041, 1, 1), ())
    plan = Term("plan", None, None, expiry=date(year, 1, 1))
    assert assign(plan) == Assignment("plan", None, "quarantine", False, False, True)
    with pytest.raises(ValueError, match="invalid screening request"):
        gate(ledger, year)
    with pytest.raises(ValueError, match="year outside"):
        annual(ledger, year)


def test_screen_counts_and_options_require_valid_types_and_ranges():
    for counts in [(-1, 1, 0, 1), (0, 1, -1, 1), (2, 1, 0, 2), (0, 1, 2, 1),
                   (False, 0, 0, 0), (0, 1.0, 0, 1), (0, 0, True, 1), (0, 0, 0, 0.0)]:
        with pytest.raises(ValueError, match="inconsistent denominators"):
            Gate(*counts)
    with pytest.raises(ValueError, match="invalid screening request"):
        gate(story(), 2035, omit_schedule=0)
    with pytest.raises(TypeError, match="expected a Scenario"):
        annual(story(), 2035, "MAIN")
    with pytest.raises(ValueError, match="year outside"):
        annual(story(), 2035.0)


def test_schedule_needs_a_consistent_date_but_may_lack_a_start():
    scheduled = Term("plan", "red", day(2), expiry=day(2))
    assert assign(scheduled) == Assignment("plan", 2035, "schedule", False, False, True)
    assert assign(replace(scheduled, expiry=day(1))) == Assignment(
        "plan", None, "unassigned", False, False, True)
    assert assign(replace(scheduled, start=None)) == assign(scheduled)
    conflict = replace(scheduled, end=End.CONFLICT, closed=day(3), expiry=date(2036, 6, 1))
    assert assign(conflict) == Assignment("plan", 2035, "return", False, False, True)


def test_schedules_can_block_publication_even_when_the_audit_passes():
    sample = story()
    plans = tuple(Term(f"plan-{i}", None, None, expiry=day(5)) for i in range(4))
    ledger = Ledger(sample.cutoff, sample.terms + plans)
    assert gate(ledger, 2035, omit_schedule=True) == Gate(1, 3, 0, 3)
    result = annual(ledger, 2035)
    assert result.gate == Gate(1, 3, 4, 7)
    assert result.reasons == ("unknown share above half",)
    assert result.retention is result.exit_share is None
    assert annual_paths(ledger, 2035) == ()


def test_quarantined_schedule_and_retirement_upper_limit():
    sample = story()
    future = date(2041, 1, 1)
    active = Term("new", "red", OPEN, (Span(OPEN, day(5)),), expiry=future)
    ledger = Ledger(sample.cutoff, sample.terms + (active,))
    assert assign(active) == Assignment("new", None, "quarantine", False, False, True)
    assert annual(ledger, 2035) == annual(sample, 2035)
    assert tenure(ledger, 2035) == tenure(sample, 2035)
    retired = replace(active, end=End.RETIREMENT, expiry=day(6), retirement_by=future)
    assert assign(retired) == assign(active)
    assert assign(replace(retired, retirement_by=date(2040, 12, 31))) == Assignment(
        "new", 2035, "schedule", False, False, False)


def test_proxy_only_bridge_cannot_establish_independent_opening():
    sample = story()
    spans = (Span(OPEN, day(1), True), Span(day(1), day(3)), Span(day(3), day(4), True))
    bridge = replace(sample.terms[1], spans=spans)
    ledger = Ledger(sample.cutoff, (sample.terms[0], bridge) + sample.terms[2:])
    assert annual(ledger, 2035).size == 10
    result = annual(ledger, 2035, Scenario.INDEPENDENT)
    assert (result.scenario, result.size, result.organisations) == (Scenario.INDEPENDENT, 9, 8)
    assert all(s.key != bridge.key for s in annual_paths(ledger, 2035, Scenario.INDEPENDENT))


def test_opening_firm_count_requires_distinct_known_keys():
    rows = tuple(Term(f"term-{i}", f"firm-{i}", OPEN, (Span(OPEN, day(5)),)) for i in range(5))
    rows = (replace(rows[0], end=End.RETURN, closed=day(5)),) + rows[1:]
    result = annual(Ledger(day(5), rows), 2035)
    assert (result.organisations, result.exit_share, result.retention) == (5, 1 / 5, 4 / 5)
    for org in (rows[0].org, None):
        thin = rows[:-1] + (replace(rows[-1], org=org),)
        blocked = annual(Ledger(day(5), thin), 2035)
        assert (blocked.size, blocked.organisations) == (5, 4)
        assert blocked.exit_share is blocked.retention is None
        assert blocked.reasons == ("fewer than five opening organisations",)


def test_terminal_events_are_not_counted_twice():
    # Two confirmed returns, a proxy and a retirement all end on the cutoff.
    rows = tuple(Term(str(i), f"company-{i}", OPEN, (Span(OPEN, day(7)),)) for i in range(6))
    rows = (replace(rows[0], end=End.PROXY, expiry=day(7)),
            replace(rows[1], end=End.RETIREMENT, closed=day(7)),
            replace(rows[2], end=End.RETURN, closed=day(7)),
            replace(rows[3], end=End.RETURN, closed=day(7)), *rows[4:])
    result = annual(Ledger(day(7), rows), 2035)
    assert (result.observed, result.proxies, result.retired) == (2, 1, 1)
    assert (result.early_censors, result.followed, result.size) == (0, 2, 6)
    assert (result.coverage, result.strict_coverage) == (6, 5)
    assert (result.retention, result.exit_share) == (0.5, 1 / 3)


def retirement_path(term, mode):
    # A new signing supplies a verified return for screening, outside the opening group.
    other = Term("other", "red", day(2), (Span(day(2), day(3)),), End.RETURN, day(3))
    return annual_paths(Ledger(day(420), (other, term)), 2035, mode)


@pytest.mark.parametrize("mode", [Scenario.EARLY, Scenario.LATE])
def test_no_extrapolation_from_an_open_retirement_or_later_evidence(mode):
    admin = Term("admin", "blue", OPEN, (Span(OPEN, day(2)),), End.RETIREMENT)
    assert retirement_path(admin, mode) == (Segment("admin", "blue", 0, 2, Cause.RETIRED),)
    later = replace(admin, spans=admin.spans + (Span(day(370), day(380)),), closed=day(380))
    assert retirement_path(later, mode) == (Segment("admin", "blue", 0, 2, Cause.CENSOR),)


def test_interval_changes_only_the_final_supported_segment():
    spans = (Span(day(-10), day(-5)), Span(OPEN, day(2)),
             Span(day(6), day(9)), Span(day(15), day(18)))
    admin = Term("admin", "blue", day(-10), spans, End.RETIREMENT, retirement_by=day(20))
    gaps = (Segment("admin", "blue", 0, 2, Cause.GAP),
            Segment("admin", "blue", 6, 9, Cause.GAP))
    for mode, last in [(Scenario.EARLY, 18), (Scenario.LATE, 20)]:
        assert retirement_path(admin, mode) == gaps + (
            Segment("admin", "blue", 15, last, Cause.ASSUMED),)

    before = replace(admin, spans=spans[:1], retirement_by=OPEN)
    assert retirement_path(before, Scenario.LATE) == ()
    with pytest.raises(ValueError, match="invalid retirement bracket"):
        replace(admin, retirement_by=day(18))
    with pytest.raises(ValueError, match="invalid retirement bracket"):
        replace(admin, spans=spans + (Span(day(19), day(19)),))


def test_disputed_counts_and_status_conflicts_have_different_denominators():
    conflict = Term("conflict", "red", OPEN, end=End.CONFLICT, closed=day(5))
    disputed = Term("disputed", "green", OPEN, end=End.PROXY, expiry=day(5),
                    date_disputed=True)
    unknown = Term("unknown", "gold", OPEN, end=End.UNKNOWN)
    assert assign(disputed) == Assignment("disputed", 2035, "proxy", True, True, True)
    assert assign(unknown) == Assignment("unknown", None, "unassigned", False, False, True)
    check = gate(Ledger(day(5), (conflict, disputed, unknown)), 2035)
    assert check == Gate(1, 1, 2, 2)
    assert check.stops == ("proxy share at least half", "unknown share above half")
    assert Gate(0, 0, 0, 1).stops == ("no ordinary exits",)
    assert Gate(0, 0, 0, 0).stops == ("no ordinary exits", "no assigned terms")


def test_historical_year_uses_calendar_days_even_for_older_contracts():
    sample = story()
    earlier = tuple(replace(term, start=date(2032, 2, 29)) for term in sample.terms)
    ledger = Ledger(sample.cutoff, earlier)
    for mode in Scenario:
        assert annual_paths(ledger, 2035, mode) == annual_paths(sample, 2035, mode)
        assert annual(ledger, 2035, mode) == annual(sample, 2035, mode)


def test_assignment_checks_each_date_even_when_a_return_takes_priority():
    term = Term("entry", "orange", OPEN, (Span(OPEN, day(2)),), End.RETURN, day(2))
    assert assign(term) == Assignment("entry", 2035, "return", True, False, False)
    with pytest.raises(ValueError, match="unsupported endpoint"):
        assign(replace(term, closed=day(3)))
    blocked = Assignment("entry", None, "quarantine", False, False, True)
    assert assign(replace(term, expiry=date(2041, 1, 1))) == blocked
    assert assign(replace(term, end=End.CONFLICT, closed=date(2041, 1, 1))) == blocked
    later = Span(day(2), date(2041, 1, 1))
    assert assign(replace(term, end=End.OPEN, closed=None, spans=(later,))) == blocked


def test_multiple_date_sources_keep_their_distinct_roles():
    future = date(2041, 1, 1)
    spans = (Span(OPEN, day(1)), Span(day(2), future))
    assert assign(Term("x", "red", OPEN, spans)).source == "quarantine"
    assert assign(Term("x", None, None, end=End.RETURN, closed=day(1))) == Assignment(
        "x", 2035, "return", True, False, True)
    assert assign(Term("x", None, OPEN, end=End.RETURN, closed=OPEN)) == Assignment(
        "x", 2034, "return", True, False, False)
    assert assign(Term("x", None, OPEN, end=End.CONFLICT, expiry=day(1))).source == "schedule"
    assert assign(story().terms[1]) == Assignment("b", 2035, "proxy", True, True, False)
    for kwargs in (dict(end=End.OPEN, spans=spans[:1]), dict(end=End.RETIREMENT)):
        with pytest.raises(ValueError, match="interval retirement"):
            Term("x", None, OPEN, retirement_by=day(2), **kwargs)
    with pytest.raises(TypeError):
        Term("x", None, OPEN, spans[:1], End.RETIREMENT, retirement_by=3)
    with pytest.raises(ValueError, match="after cutoff"):
        Ledger(day(1), (Term("x", None, OPEN, spans[:1], End.RETIREMENT,
                             retirement_by=day(2)),))


def test_initial_reporting_year_and_subsequent_year_can_both_pass():
    start = date(2033, 1, 1)
    seen = Term("prior", "red", start, (Span(start, day(1)),), End.RETURN, day(1))
    later = Term("new", "blue", day(368), (Span(day(368), day(370)),), End.RETURN, day(370))
    ledger = Ledger(day(370), (seen, later))
    assert tenure(ledger, 2035) == (Segment("prior", "red", 729, 730, Cause.RETURN),
                                   Segment("new", "blue", 0, 2, Cause.RETURN))
    assert annual_paths(ledger, 2035) == (Segment("prior", "red", 0, 1, Cause.RETURN),)
    assert Gate(0, 0, 0, 0).stops == ("no ordinary exits", "no assigned terms")
    assert Gate(0, 0, 0, 1).stops == ("no ordinary exits",)
    with pytest.raises(ValueError, match="inconsistent denominators"):
        Gate(0, 2, 0, 1)
