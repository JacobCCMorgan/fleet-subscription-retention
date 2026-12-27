"""Synthetic opening groups, year assignment and stopping conditions."""
from dataclasses import replace
from datetime import date

import pytest

from fsr.retention.annual import Gate, Scenario, annual, annual_paths, assign, gate, tenure
from fsr.retention.evidence import End, Ledger, Span, Term
from fsr.retention.exposure import Cause
from fsr.retention.synthetic_terms import story

L = story()
YEAR = 2035
START = date(2034, 12, 31)
STOP = L.cutoff
FULL = (Span(START, STOP),)


def test_two_estimands_and_conservation():
    x = annual(L, YEAR)
    assert (x.size, x.organisations) == (10, 9)
    assert (x.observed, x.proxies, x.retired, x.early_censors, x.followed) == (2, 1, 1, 0, 6)
    assert (x.coverage, x.strict_coverage) == (9, 8)
    assert x.gate == Gate(1, 3, 0, 3)
    assert x.exit_share == 1 / 5 and x.reasons == ()
    assert x.retention == pytest.approx(0.675, rel=0, abs=1e-12)
    assert x.retention != 1 - x.exit_share


@pytest.mark.parametrize("mode", [Scenario.EARLY, Scenario.LATE, Scenario.INDEPENDENT])
def test_scenarios_keep_the_primary_screen(mode):
    alt = annual(L, YEAR, mode)
    assert alt.gate == annual(L, YEAR).gate
    assert alt.exit_share == 1 / 5
    if mode is Scenario.INDEPENDENT:
        assert (alt.assumed, alt.early_censors, alt.proxies, alt.coverage) == (0, 1, 0, 8)
        expected = 9 / 10 * 6 / 7
    else:
        assert (alt.assumed, alt.retired, alt.coverage) == (1, 1, 9)
        expected = 0.590625
    assert alt.retention == pytest.approx(expected, rel=0, abs=1e-12)


def test_no_proxy_no_implied_opening():
    b = replace(L.terms[1], spans=(Span(START, date(YEAR, 1, 4), True),))
    ledger = Ledger(STOP, (L.terms[0], b, *L.terms[2:]))
    assert annual(ledger, YEAR).size == 10
    assert annual(ledger, YEAR, Scenario.INDEPENDENT).size == 9


def test_proxy_at_cutoff_is_not_strict_coverage():
    b = replace(L.terms[1], spans=FULL, expiry=STOP)
    x = annual(Ledger(STOP, (L.terms[0], b, *L.terms[2:])), YEAR)
    assert (x.proxies, x.coverage, x.strict_coverage) == (1, 9, 8)


def test_bracket_changes_only_assumptions():
    c = replace(L.terms[2], closed=None, retirement_by=date(YEAR, 1, 9))
    ledger = Ledger(STOP, (L.terms[0], L.terms[1], c, *L.terms[3:]))
    for mode, leave, cause in [(Scenario.MAIN, 6, Cause.RETIRED),
                               (Scenario.EARLY, 6, Cause.ASSUMED),
                               (Scenario.LATE, 9, Cause.ASSUMED)]:
        result = annual(ledger, YEAR, mode)
        part = annual_paths(ledger, YEAR, mode)[2]
        assert (part.leave, part.cause, result.coverage) == (leave, cause, 9)
    with pytest.raises(ValueError):
        replace(c, retirement_by=c.spans[-1].through)
    with pytest.raises(ValueError):
        replace(c, closed=STOP)
    with pytest.raises(ValueError):
        Ledger(STOP, (replace(c, retirement_by=date(YEAR, 1, 11)),))


def test_year_priority_and_quarantine():
    future = date(2036, 1, 1)
    returned = replace(L.terms[0], expiry=future)
    conflict = Term("conflict", None, START, end=End.CONFLICT, closed=STOP, expiry=future)
    missing = Term("missing", None, None, end=End.PROXY, expiry=STOP)
    undated = Term("unknown", None, None, end=End.UNKNOWN)
    quarantined = Term("old", None, date(1999, 1, 1), expiry=STOP)
    ledger = Ledger(STOP, (returned, conflict, missing, undated, quarantined))
    assert gate(ledger, YEAR) == Gate(1, 2, 2, 3)
    assert gate(ledger, YEAR + 1) == Gate(0, 0, 0, 0)
    assert assign(undated).source == "unassigned"
    assert assign(quarantined).source == "quarantine"
    assert len(annual(ledger, YEAR).gate.stops) == 2
    assert not annual_paths(ledger, YEAR) and not tenure(ledger, YEAR)
    assert annual(ledger, YEAR).exit_share is None


def test_two_exact_boundaries_and_schedule_comparison():
    rows = tuple(Term(str(i), "firm", START, FULL, End.PROXY, expiry=STOP)
                 if i < 19 else Term(str(i), "firm", START, FULL, End.RETURN, STOP)
                 for i in range(40))
    rows += tuple(Term(str(i), "firm", START, FULL if i < 100 else (), expiry=STOP)
                  for i in range(40, 200))
    ledger = Ledger(STOP, rows)
    assert gate(ledger, YEAR) == Gate(19, 40, 100, 200)
    assert not gate(ledger, YEAR).stops
    assert gate(ledger, YEAR, omit_schedule=True) == Gate(19, 40, 0, 40)
    lost = rows[:99] + (replace(rows[99], spans=()),) + rows[100:]
    assert gate(Ledger(STOP, lost), YEAR).stops == ("unknown share above half",)
    more = (replace(rows[19], end=End.PROXY, closed=None, expiry=STOP),)
    assert gate(Ledger(STOP, rows[:19] + more + rows[20:]), YEAR).stops == (
        "proxy share at least half",)
    with pytest.raises(ValueError):
        Gate(0, 2, 0, 1)


def test_empty_and_unsupported_end():
    empty = annual(Ledger(STOP, ()), YEAR)
    assert len(empty.reasons) == 3 and empty.retention is empty.exit_share is None
    short = annual(Ledger(date(YEAR, 1, 11), L.terms), YEAR)
    assert short.exit_share == 0.2
    assert short.retention is None and short.reasons == ("unsupported tail",)
    thin = annual(Ledger(STOP, L.terms[:-2]), YEAR)
    assert thin.exit_share == 0.25 and thin.retention is None
    assert annual(Ledger(STOP, L.terms[:4]), YEAR).exit_share is None


def test_failed_first_year_requires_new_evidence():
    old = date(2033, 12, 31)
    t = Term("old", None, old, (Span(old, STOP),))
    ledger = Ledger(STOP, (*L.terms, t))
    assert "old" not in {s.key for s in tenure(ledger, YEAR - 1)}
    assert "old" in {s.key for s in tenure(ledger, YEAR)}
    with pytest.raises(ValueError):
        annual(ledger, YEAR + 1)


@pytest.mark.parametrize("end", [End.PROXY, End.RETURN])
def test_disputed_exit_day_retains_only_counts(end):
    opts = dict(expiry=STOP) if end is End.PROXY else dict(closed=STOP)
    row = Term("extra", "cyan", START, end=end, **opts)
    with pytest.raises(ValueError, match="unsupported"):
        annual(Ledger(STOP, (*L.terms, row)), YEAR)
    disputed = replace(row, date_disputed=True)
    assert assign(disputed).ordinary and assign(disputed).unknown
    ledger = Ledger(STOP, (*L.terms, disputed))
    assert annual(ledger, YEAR).size == 10
    assert gate(ledger, YEAR) == Gate(1 + int(end is End.PROXY), 4, 1, 4)
    assert not any(p.key == row.key for p in tenure(ledger, YEAR))
    with pytest.raises(ValueError):
        replace(disputed, end=End.OPEN, closed=None)


def test_bracket_cannot_establish_an_opening():
    earlier = date(2034, 1, 1)
    t = Term("extra", "cyan", earlier, (Span(earlier, START),), End.RETIREMENT,
             retirement_by=STOP)
    ledger = Ledger(STOP, (*L.terms, t))
    assert annual(ledger, YEAR).size == 10
    with pytest.raises(ValueError, match="straddles"):
        annual(ledger, YEAR, Scenario.LATE)


@pytest.mark.parametrize("year", [None, True, 2035.0, 1998])
def test_no_null_or_non_policy_years(year):
    with pytest.raises(ValueError):
        gate(L, year)
    with pytest.raises(ValueError):
        tenure(L, year)


def test_follow_up_to_the_penultimate_day_is_early_censoring():
    start = date(2034, 12, 1)
    finish = date(2035, 12, 31)
    terms = tuple(Term(str(i), f"firm-{i}", start, (Span(start, finish),)) for i in range(4))
    short = Term("short", "fifth", start, (Span(start, date(2035, 12, 30)),))
    result = annual(Ledger(finish, terms + (short,)), 2035)
    assert (result.size, result.followed, result.early_censors) == (5, 4, 1)
    assert (result.coverage, result.strict_coverage) == (4, 4)
    assert result.retention is None
    assert result.reasons == ("no ordinary exits", "no assigned terms")


def test_late_retirement_beyond_year_end_censors_without_increasing_coverage():
    start = date(2034, 12, 1)
    cutoff = date(2036, 6, 30)
    returned = date(2035, 6, 30)
    ongoing = tuple(Term(str(i), f"firm-{i}", start, (Span(start, cutoff),)) for i in range(4))
    retirement = Term("admin", "fifth", start, (Span(start, date(2035, 11, 30)),),
                      End.RETIREMENT, retirement_by=date(2036, 2, 15))
    closed = Term("exit", "sixth", start, (Span(start, returned),), End.RETURN, returned)
    ledger = Ledger(cutoff, ongoing + (retirement, closed))
    main, early, late = (annual(ledger, 2035, mode)
                         for mode in (Scenario.MAIN, Scenario.EARLY, Scenario.LATE))
    for result in (main, early, late):
        assert (result.size, result.observed, result.retired, result.followed) == (6, 1, 1, 4)
        assert (result.coverage, result.strict_coverage) == (5, 5)
    for result in (main, early):
        assert result.retention is None and result.reasons == ("fewer than five organisations",)
    assert (main.assumed, early.assumed, late.assumed) == (0, 1, 0)
    assert late.reasons == () and late.retention == pytest.approx(5 / 6, rel=0, abs=1e-12)
    last = next(p for p in annual_paths(ledger, 2035, Scenario.LATE) if p.key == "admin")
    assert (last.leave, last.cause) == (365, Cause.CENSOR)

    # On the last day itself the late endpoint is an event, not a censor.
    at_end = replace(retirement, retirement_by=date(2035, 12, 31))
    boundary = annual(Ledger(cutoff, ongoing + (at_end, closed)), 2035, Scenario.LATE)
    assert boundary.assumed == 1 and boundary.coverage == boundary.strict_coverage == 5
    assert boundary.retention == pytest.approx(2 / 3, rel=0, abs=1e-12)


def test_verified_return_on_signing_day_counts_without_positive_exposure():
    term = Term("same", "violet", STOP, end=End.RETURN, closed=STOP)
    ledger = Ledger(STOP, (term,))
    assert gate(ledger, YEAR) == Gate(0, 1, 0, 1)
    assert not tenure(ledger, YEAR)
    assert annual(ledger, YEAR).size == 0


def test_first_credited_day_controls_reentry_after_a_withheld_year():
    start = date(2033, 12, 31)
    old = Term("old", "red", start, (Span(start, STOP),))
    fresh = Term("fresh", "blue", start, (Span(START, STOP),))
    ledger = Ledger(STOP, (*L.terms, old, fresh))
    assert gate(ledger, 2034).stops and not gate(ledger, 2035).stops
    parts = {p.key: p for p in tenure(ledger, 2034)}
    assert "old" not in parts
    assert (parts["fresh"].enter, parts["fresh"].leave) == (365, 375)
