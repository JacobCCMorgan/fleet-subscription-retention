"""Event-time sweep for daily, left-truncated observations."""
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from itertools import groupby

from .exposure import Cause, EVENTS, Segment


@dataclass(frozen=True)
class Risk:
    day: int
    at_risk: int
    organisations: int
    enter_after: int
    returns: int
    proxies: int
    assumed: int
    retired: int
    interrupted: int
    censored: int
    survival: float | None
    reason: str | None

    @property
    def events(self):
        return self.returns + self.proxies + self.assumed


def _prepare(parts: Iterable[Segment], days: Iterable[int]):
    horizons = tuple(days)
    if not horizons or any(type(d) is not int or d <= 0 for d in horizons):
        raise ValueError("request positive day numbers")
    parts = tuple(parts)
    if not all(isinstance(s, Segment) for s in parts):
        raise TypeError("expected segments")
    changes = defaultdict(lambda: ([], []))
    for key, group in groupby(sorted(parts, key=lambda s: (s.key, s.enter)), lambda s: s.key):
        last = None
        for s in group:
            if last and (s.org != last.org or s.enter <= last.leave or last.cause is not Cause.GAP):
                raise ValueError("inconsistent subscription path")
            changes[s.enter][0].append(s)
            changes[s.leave][1].append(s)
            last = s
        if last.cause is Cause.GAP:
            raise ValueError("interruption without a later segment")
    for day in horizons:
        changes[day]
    return tuple((day, *changes[day]) for day in sorted(changes))


def _sweep(schedule, *, weights=None):
    """Weights carry whole firms. Replicates check support, never disclosure again."""
    active = Counter()
    size = 0
    product = 1.0
    failure = None
    last = max((day for day, _, ends in schedule
                if any(weights is None or weights.get(s.org, 0) for s in ends)), default=0)
    seen = False
    for day, starts, ends in schedule:
        counts = Counter()
        for s in ends:
            counts[s.cause] += 1 if weights is None else weights.get(s.org, 0)
        failures = sum(counts[c] for c in EVENTS)
        if day and not size and failure is None:
            if not seen:
                failure = "no initial support"
            elif day > last:
                failure = "unsupported tail"
            else:
                failure = "interrupted support"
        if size:
            seen = True
            product *= (size - failures) / size
        firms = len(active) - int(None in active)
        reason = "origin" if day == 0 else failure
        if reason is None and weights is None and firms < 5:
            reason = "fewer than five organisations"
        for s in ends:
            n = 1 if weights is None else weights.get(s.org, 0)
            if n:
                active[s.org] -= n
                if active[s.org] == 0:
                    del active[s.org]
        incoming = 0
        for s in starts:
            n = 1 if weights is None else weights.get(s.org, 0)
            if n:
                active[s.org] += n
                incoming += n
        yield Risk(day, size, firms, incoming, counts[Cause.RETURN], counts[Cause.PROXY],
                   counts[Cause.ASSUMED], counts[Cause.RETIRED], counts[Cause.GAP],
                   counts[Cause.CENSOR], None if reason else product, reason)
        size += incoming - sum(counts.values())


def risk_table(parts: Iterable[Segment], days: Iterable[int]) -> tuple[Risk, ...]:
    """Return the full diagnostic table, including entry and censor-only days."""
    return tuple(_sweep(_prepare(parts, days)))
