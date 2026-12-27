"""Keep year assignment, evidence quality and the opening cohort separate."""
from dataclasses import dataclass, replace
from datetime import date, timedelta
from enum import Enum

from .evidence import End, Ledger, Span, Term
from .exposure import Cause, Segment, observed_years, segments
from .risk import risk_table


class Scenario(Enum):
    MAIN = "qualified proxies"
    INDEPENDENT = "independent support only"
    EARLY = "retirement as exit at lower endpoint"
    LATE = "retirement as exit at upper endpoint"


@dataclass(frozen=True)
class Assignment:
    key: str
    year: int | None
    source: str
    ordinary: bool
    proxy: bool
    unknown: bool


def assign(term: Term) -> Assignment:
    dates = (term.start, term.closed, term.expiry, term.retirement_by,
             *(d for s in term.spans for d in (s.after, s.through)))
    if any(d and not 2000 <= d.year <= 2040 for d in dates):
        return Assignment(term.key, None, "quarantine", False, False, True)
    if term.stop and term.end is not End.CONFLICT:
        segments(term)  # Validate endpoint support even outside the opening group.
    ordinary = term.end in (End.RETURN, End.PROXY)
    proxy = term.end is End.PROXY
    if term.closed and term.end in (End.RETURN, End.CONFLICT):
        year, source = term.closed.year, "return"
    elif proxy:
        year, source = term.expiry.year, "proxy"
    elif term.expiry and (not term.start or term.expiry >= term.start):
        year, source = term.expiry.year, "schedule"
    else:
        year, source = None, "unassigned"
    # A supported point can inform evidence quality without adding positive time.
    known = not term.date_disputed and term.start is not None and (ordinary or bool(term.spans))
    return Assignment(term.key, year, source, ordinary, proxy, not known)


@dataclass(frozen=True)
class Gate:
    proxies: int
    ordinary: int
    unknown: int
    assigned: int

    def __post_init__(self):
        counts = (self.proxies, self.ordinary, self.unknown, self.assigned)
        if any(type(n) is not int for n in counts) or not (
            0 <= self.proxies <= self.ordinary <= self.assigned and
            0 <= self.unknown <= self.assigned
        ):
            raise ValueError("inconsistent denominators")

    @property
    def stops(self) -> tuple[str, ...]:
        reasons = []
        if not self.ordinary:
            reasons.append("no ordinary exits")
        elif 2 * self.proxies >= self.ordinary:
            reasons.append("proxy share at least half")
        if not self.assigned:
            reasons.append("no assigned terms")
        elif 2 * self.unknown > self.assigned:
            reasons.append("unknown share above half")
        return tuple(reasons)


def gate(ledger: Ledger, year: int, *, omit_schedule: bool = False) -> Gate:
    if type(year) is not int or not 2000 <= year <= 2040 or type(omit_schedule) is not bool:
        raise ValueError("invalid screening request")
    rows = [a for a in map(assign, ledger.terms)
            if a.year == year and not (omit_schedule and a.source == "schedule")]
    return Gate(sum(a.proxy for a in rows), sum(a.ordinary for a in rows),
                sum(a.unknown for a in rows), len(rows))


def _eligible(ledger: Ledger):
    for term in ledger.terms:
        if assign(term).source != "quarantine":
            yield term


def tenure(ledger: Ledger, first: int, *, include_proxy: bool = True) -> tuple[Segment, ...]:
    """Use only passing years and require new support after a withheld year."""
    _window(ledger, first)
    years = frozenset(y for y in range(first, ledger.cutoff.year + 1)
                      if not gate(ledger, y).stops)
    if not years:
        return ()
    parts = []
    for term in _eligible(ledger):
        # Do not carry evidence through an excluded leading year.
        if min(years) > first:
            first_day = date(min(years), 1, 1)
            periods = tuple(
                s for s in term.spans
                if s.after < s.through and (
                    s.after >= first_day or s.after == first_day - timedelta(days=1)
                )
            )
            if not periods:
                continue
            term = replace(term, spans=periods)
        parts.extend(observed_years(term, years, include_proxy=include_proxy))
    return tuple(parts)


@dataclass(frozen=True)
class Annual:
    gate: Gate
    scenario: Scenario
    size: int
    organisations: int
    observed: int
    proxies: int
    retired: int
    early_censors: int
    followed: int
    coverage: int
    strict_coverage: int
    assumed: int
    exit_share: float | None
    retention: float | None
    reasons: tuple[str, ...]


def _window(ledger, year):
    if type(year) is not int or not 2000 <= year <= min(2040, ledger.cutoff.year):
        raise ValueError("year outside the analysis range")
    return Span(date(year - 1, 12, 31), min(ledger.cutoff, date(year, 12, 31)))


def _paths(ledger, window, scenario):
    if not isinstance(scenario, Scenario):
        raise TypeError("expected a Scenario")
    for t in _eligible(ledger):
        if (scenario is Scenario.LATE and t.retirement_by
                and t.spans[-1].through <= window.after < t.retirement_by):
            raise ValueError("retirement bracket straddles opening without independent support")
        if not t.at_opening(window.through.year):
            continue
        path = segments(t, window=window, calendar=True,
                        include_proxy=scenario is not Scenario.INDEPENDENT)
        if not path or path[0].enter:
            continue
        yield t, path


def _hypothesis(term, path, window, scenario):
    if scenario not in (Scenario.EARLY, Scenario.LATE) or term.end is not End.RETIREMENT:
        return path
    if term.closed:
        when = term.closed
    elif term.retirement_by:
        when = term.spans[-1].through if scenario is Scenario.EARLY else term.retirement_by
    else:
        return path
    if path[-1].cause is not Cause.RETIRED:
        return path
    # A bracket changes hypothetical follow-up only, never observed coverage.
    finish = min(when, window.through)
    cause = Cause.ASSUMED if when <= window.through else Cause.CENSOR
    return path[:-1] + (replace(path[-1], leave=(finish - window.after).days, cause=cause),)


def annual_paths(ledger: Ledger, year: int, scenario: Scenario = Scenario.MAIN
                 ) -> tuple[Segment, ...]:
    """For eligible annual diagnostics. Do not release intermediate products."""
    w = _window(ledger, year)
    if gate(ledger, year).stops:
        return ()
    return tuple(s for t, path in _paths(ledger, w, scenario)
                 for s in _hypothesis(t, path, w, scenario))


def annual(ledger: Ledger, year: int, scenario: Scenario = Scenario.MAIN) -> Annual:
    w = _window(ledger, year)
    horizon = (w.through - w.after).days
    check = gate(ledger, year)
    rows = list(_paths(ledger, w, scenario))
    n = len(rows)
    firms = len({t.org for t, _ in rows if t.org is not None})
    ends = [p[-1] for _, p in rows]
    observed = sum(e.cause is Cause.RETURN for e in ends)
    proxies = sum(e.cause is Cause.PROXY for e in ends)
    retired = sum(e.cause is Cause.RETIRED for e in ends)
    followed = sum(e.cause is Cause.CENSOR and e.leave == horizon for e in ends)
    early = n - observed - proxies - retired - followed
    strict = observed + sum(e.leave == horizon and e.cause not in (Cause.RETURN, Cause.PROXY)
                            for e in ends)
    parts = tuple(s for t, path in rows for s in _hypothesis(t, path, w, scenario))
    assumed = sum(s.cause is Cause.ASSUMED for s in parts)
    reasons = check.stops
    if not n:
        reasons += ("empty opening group",)
    elif firms < 5:
        reasons += ("fewer than five opening organisations",)
    share = retention = None
    if not reasons:
        share = observed / n
        final = risk_table(parts, [horizon])[-1]
        retention = final.survival
        if final.reason:
            reasons = (final.reason,)
    return Annual(check, scenario, n, firms, observed, proxies, retired, early, followed,
                  strict + proxies, strict, assumed, share, retention, reasons)
