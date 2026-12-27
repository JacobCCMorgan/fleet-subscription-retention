"""Calendar evidence, separate from tenure and from reporting decisions."""
from dataclasses import dataclass
from datetime import date
from enum import Enum


class End(Enum):
    OPEN = "no known exit"
    RETURN = "observed return"
    PROXY = "qualified expiry proxy"
    RETIREMENT = "administrative retirement"
    UNKNOWN = "unlocated closure"
    CONFLICT = "unresolved status"


def _day(value: date) -> None:
    if type(value) is not date:
        raise TypeError("expected a business date without a time zone or clock")


def _key(value: str) -> None:
    if type(value) is not str or not value or value.strip() != value:
        raise ValueError("supply a nonempty canonical identifier")


@dataclass(frozen=True)
class Span:
    """Evidence over (after, through]. A point alone contributes no time."""

    after: date
    through: date
    proxy_only: bool = False

    def __post_init__(self):
        _day(self.after)
        _day(self.through)
        if self.after > self.through or type(self.proxy_only) is not bool:
            raise ValueError("invalid observation")

    def covers(self, day: date) -> bool:
        _day(day)
        return self.after < day <= self.through


@dataclass(frozen=True)
class Term:
    """One subscription. The caller resolves identity and qualifies the evidence."""

    key: str
    org: str | None
    start: date | None
    spans: tuple[Span, ...] = ()
    end: End = End.OPEN
    closed: date | None = None
    expiry: date | None = None
    retirement_by: date | None = None
    date_disputed: bool = False

    def __post_init__(self):
        _key(self.key)
        if self.org is not None:
            _key(self.org)
        for day in (self.start, self.closed, self.expiry, self.retirement_by):
            if day is not None:
                _day(day)
        if not isinstance(self.end, End) or type(self.spans) is not tuple:
            raise TypeError("expected an End and a tuple of spans")
        if type(self.date_disputed) is not bool or (
            self.date_disputed and self.end not in (End.RETURN, End.PROXY)
        ):
            raise ValueError("date disputes require a located ordinary exit")
        if self.end is End.RETURN and self.closed is None:
            raise ValueError("a return requires its own date")
        if self.closed is not None and self.end not in (End.RETURN, End.RETIREMENT, End.CONFLICT):
            raise ValueError("unexpected closure date")
        if self.end is End.PROXY and self.expiry is None:
            raise ValueError("a qualified proxy requires an expiry")
        if self.stop and self.start and self.stop < self.start:
            raise ValueError("exit before start")
        previous = self.start
        for period in self.spans:
            if not isinstance(period, Span):
                raise TypeError("expected a Span")
            if previous is None or previous > period.after:
                raise ValueError("missing origin, overlap or out-of-order observation")
            if period.proxy_only and self.end is not End.PROXY:
                raise ValueError("proxy support without a qualified proxy")
            if self.stop and period.through > self.stop:
                raise ValueError("observation after closure")
            previous = period.through

        if self.retirement_by is not None:
            if self.end is not End.RETIREMENT or self.closed or not self.spans:
                raise ValueError("expected an interval retirement")
            last = self.spans[-1]
            if last.after == last.through or last.through >= self.retirement_by:
                raise ValueError("invalid retirement bracket")

    @property
    def stop(self) -> date | None:
        return self.expiry if self.end is End.PROXY else self.closed

    def at_opening(self, year: int) -> bool:
        opening = date(year, 1, 1)
        return bool(not self.date_disputed and self.start and self.start < opening and
                    any(s.covers(opening) for s in self.spans))


@dataclass(frozen=True)
class Ledger:
    """Validated input at a shared business cutoff. Expiry may be prospective."""

    cutoff: date
    terms: tuple[Term, ...]

    def __post_init__(self):
        _day(self.cutoff)
        if type(self.terms) is not tuple or not all(isinstance(t, Term) for t in self.terms):
            raise TypeError("expected a tuple of terms")
        if len({t.key for t in self.terms}) != len(self.terms):
            raise ValueError("duplicate subscription")
        for term in self.terms:
            dates = (term.start, term.stop, term.retirement_by, *(s.through for s in term.spans))
            if any(d and d > self.cutoff for d in dates):
                raise ValueError("evidence after cutoff")

    def opening(self, year: int) -> tuple[Term, ...]:
        return tuple(t for t in self.terms if t.at_opening(year))

    def new(self, year: int) -> tuple[Term, ...]:
        return tuple(t for t in self.terms if t.start and t.start.year == year)
