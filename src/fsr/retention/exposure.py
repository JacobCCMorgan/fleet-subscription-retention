"""Map credited business days to contract age or a fixed calendar origin."""
from dataclasses import dataclass, replace
from datetime import date, timedelta
from enum import Enum

from .evidence import End, Span, Term, _key


class Cause(Enum):
    RETURN = "return"
    PROXY = "proxy"
    ASSUMED = "assumed exit"
    RETIRED = "administrative censor"
    CENSOR = "last support"
    GAP = "interruption"


EVENTS = frozenset({Cause.RETURN, Cause.PROXY, Cause.ASSUMED})


@dataclass(frozen=True)
class Segment:
    key: str
    org: str | None
    enter: int
    leave: int
    cause: Cause

    def __post_init__(self):
        _key(self.key)
        if self.org is not None:
            _key(self.org)
        if type(self.enter) is not int or type(self.leave) is not int:
            raise TypeError("age must be an integer")
        if not 0 <= self.enter < self.leave or not isinstance(self.cause, Cause):
            raise ValueError("invalid segment")


def _blocks(spans, include_proxy: bool) -> list[Span]:
    blocks: list[Span] = []
    for s in spans:
        if s.after == s.through or (s.proxy_only and not include_proxy):
            continue
        if blocks and blocks[-1].through == s.after:
            blocks[-1] = Span(blocks[-1].after, s.through)
        else:
            blocks.append(s)
    return blocks


def segments(term: Term, *, window: Span | None = None,
             calendar: bool = False, include_proxy: bool = True) -> tuple[Segment, ...]:
    """Clip, then express in days. A calendar window starts after its left edge."""
    if any(type(v) is not bool for v in (calendar, include_proxy)):
        raise TypeError("expected boolean options")
    if calendar and window is None:
        raise ValueError("calendar time requires an explicit window")
    if window is not None and (not isinstance(window, Span) or window.proxy_only):
        raise ValueError("invalid reporting window")
    if term.start is None or term.date_disputed:
        return ()
    if term.stop and term.end in (End.RETURN, End.PROXY, End.RETIREMENT):
        if term.stop > term.start and not any(s.covers(term.stop) for s in term.spans):
            raise ValueError("unsupported endpoint")
    return _translate(term, term.spans, window, calendar, include_proxy)


def _translate(term, spans, window, calendar, include_proxy):
    origin = window.after if calendar else term.start
    result = []
    for block in _blocks(spans, include_proxy):
        start = max(block.after, window.after) if window else block.after
        stop = min(block.through, window.through) if window else block.through
        if stop <= start:
            continue
        cause = Cause.CENSOR
        if stop == term.stop:
            if term.end is End.RETURN:
                cause = Cause.RETURN
            elif term.end is End.PROXY and include_proxy:
                cause = Cause.PROXY
        if term.end is End.RETIREMENT and stop == block.through:
            if stop == term.stop or (not term.stop and stop == _blocks(term.spans, True)[-1].through):
                cause = Cause.RETIRED
        if result:
            result[-1] = replace(result[-1], cause=Cause.GAP)
        result.append(Segment(term.key, term.org, (start - origin).days,
                              (stop - origin).days, cause))
    return tuple(result)


def observed_years(term: Term, years: frozenset[int], *, include_proxy: bool = True
                   ) -> tuple[Segment, ...]:
    """Intersect each source span with the first contiguous eligible year run it meets.

    A gap in eligible years requires a new span after the gap to resume observation.
    """
    if not years or term.date_disputed:
        return ()
    if any(type(y) is not int or not 1 < y <= 9999 for y in years):
        raise ValueError("invalid reporting years")
    segments(term, include_proxy=include_proxy)  # Check before clipping any evidence.
    periods = []
    for s in term.spans:
        if s.after == s.through:
            continue
        day = s.after + timedelta(days=1)
        lower = max(day, date(min(years), 1, 1))
        if lower > s.through or lower.year not in years:
            continue
        final = lower.year
        while final + 1 in years and final < s.through.year:
            final += 1
        periods.append(Span(lower - timedelta(days=1), min(s.through, date(final, 12, 31)),
                            s.proxy_only))
    return _translate(term, periods, None, False, include_proxy)
