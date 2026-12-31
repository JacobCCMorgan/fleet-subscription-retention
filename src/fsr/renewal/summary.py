"""One expiry cohort and one reading at a time. Exact counts are for analysis."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from math import sqrt

_SUBS = ("renewed", "not renewed", "pending", "immature")
_FIRMS = ("all renewed", "none renewed", "partly renewed", "undecided", "immature")


@dataclass(frozen=True)
class Decision:
    key: str
    org: str
    outcome: str
    reason: str
    flags: tuple[str, ...] = ()

    def __post_init__(self):
        if not isinstance(self.flags, tuple):
            raise ValueError("expected a tuple of flags")
        for field in (self.key, self.org, self.reason, *self.flags):
            if not isinstance(field, str) or not field or field != field.strip():
                raise ValueError("expected nonempty trimmed text")
        if len(set(self.flags)) != len(self.flags):
            raise ValueError("duplicate flag")
        if self.outcome not in (*_SUBS, "extended"):
            raise ValueError("unknown outcome")

    @property
    def category(self) -> str:
        return "pending" if self.outcome == "extended" else self.outcome


@dataclass(frozen=True)
class Share:
    count: int
    denominator: int
    value: float | None


@dataclass(frozen=True)
class Rate(Share):
    lower: float | None
    upper: float | None


def rate(count: int, denominator: int) -> Rate:
    """Cell share and 95% Wilson limits. Multiple rows per firm can make limits too narrow."""
    k, n = count, denominator
    if type(k) is not int or type(n) is not int or not 0 <= k <= n:
        raise ValueError("invalid numerator or denominator")
    if not n:
        return Rate(0, 0, None, None, None)
    z = 1.959963984540054
    p = k / n
    scale = n + z**2
    centre = (k + z**2 / 2) / scale
    radius = z * sqrt(k * (1 - p) + z**2 / 4) / scale
    return Rate(k, n, p, 0.0 if not k else centre - radius, 1.0 if k == n else centre + radius)


@dataclass(frozen=True)
class Bounds:
    """Extreme renewal scenarios with a fixed denominator, separate from Wilson limits."""
    lower: Share
    upper: Share


@dataclass(frozen=True)
class Table:
    total: int
    known: int
    counts: dict[str, int]
    all_rates: dict[str, Rate]
    known_rates: dict[str, Rate]
    bounds: dict[str, Bounds]


@dataclass(frozen=True)
class ReasonRates:
    overall: Rate
    within: Rate
    organisations: int


@dataclass(frozen=True)
class Summary:
    subscriptions: Table
    organisations: Table
    firms: dict[str, str]
    outcomes: dict[str, int]
    reasons: dict[str, int]
    flags: dict[str, int]
    reason_rates: dict[tuple[str, str], ReasonRates]


def _table(values, labels, maximum):
    counter = Counter(values)
    counts = {label: counter[label] for label in labels}
    known = labels[:-2]  # The last two categories are unresolved and immature.
    n = counter.total()
    decided = sum(counts[label] for label in known)
    event = labels[0]
    minimum = counts[event]
    limits = Bounds(Share(minimum, n, minimum / n if n else None),
                    Share(maximum, n, maximum / n if n else None))
    return Table(n, decided, counts,
                 {label: rate(counts[label], n) for label in labels},
                 {label: rate(counts[label], decided) for label in known},
                 {event: limits})


def _joint(states):
    if "pending" in states:
        return "undecided"
    if "immature" in states:
        return "immature"
    if len(states) > 1:
        return "partly renewed"
    return "all renewed" if "renewed" in states else "none renewed"


def summarise(decisions: tuple[Decision, ...], *, keys: frozenset[str] | None = None) -> Summary:
    """Pass the whole cohort. Select subscriptions by key but retain each firm's joint outcome.

    A firm can appear in more than one group. Do not sum firm counts across groups.
    A short extension stays visible in outcomes but counts as pending for analysis.
    Every reason observed in the cohort has a cell, even if absent in the selected group.
    """
    if not isinstance(decisions, (tuple, list)) or not all(isinstance(d, Decision) for d in decisions):
        raise ValueError("expected a list or tuple of decisions")
    cohort = {d.key for d in decisions}
    if len(cohort) != len(decisions):
        raise ValueError("duplicate subscription key")
    if keys is None:
        keys = cohort
    if not isinstance(keys, (set, frozenset)) or not keys <= cohort:
        raise ValueError("expected a subset of subscription keys")
    rows = [d for d in decisions if d.key in keys]
    represented = {d.org for d in rows}
    states = defaultdict(set)
    for d in decisions:
        if d.org in represented:
            states[d.org].add(d.category)
    firms = {org: _joint(values) for org, values in states.items()}

    # Even resolving every outstanding subscription favourably cannot undo a known loss.
    subs = _table((d.category for d in rows), _SUBS, sum(d.category != "not renewed" for d in rows))
    orgs = _table(firms.values(), _FIRMS, sum("not renewed" not in values for values in states.values()))
    counts = Counter((d.category, d.reason) for d in rows)
    support = defaultdict(set)
    for d in rows:
        support[d.category, d.reason].add(d.org)
    detail = {}
    for category, reason in sorted({(d.category, d.reason) for d in decisions}):
        k = counts[category, reason]
        detail[category, reason] = ReasonRates(rate(k, subs.total), rate(k, subs.counts[category]),
                                               len(support[category, reason]))
    raw = Counter(d.outcome for d in rows)
    return Summary(subs, orgs, firms, {label: raw[label] for label in (*_SUBS, "extended")},
                   dict(Counter(d.reason for d in rows)), dict(Counter(f for d in rows for f in d.flags)),
                   detail)
