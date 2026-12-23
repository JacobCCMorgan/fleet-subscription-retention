"""Reconstruct a subscription from whole, attributed records without a later snapshot."""
from collections import Counter
from dataclasses import dataclass
import datetime as dt
from zoneinfo import ZoneInfo

from .changelog import Event, normalise_unit
from .rules import _day

MAX_LINES_PER_DAY = 10


@dataclass(frozen=True)
class SnapshotEvidence:
    business_day: str
    confirmed_through: str | None = None
    available_at: str | None = None

    def __post_init__(self):
        _day(self.business_day)
        if self.confirmed_through is not None:
            if _day(self.confirmed_through) > _day(self.business_day):
                raise ValueError("coverage extends beyond the business day")
        if self.available_at is not None:
            available = business_day(self.available_at)
            if self.confirmed_through and self.confirmed_through > available:
                raise ValueError("coverage extends beyond availability")


def business_day(moment, zone="America/Los_Angeles"):
    """Convert an aware timestamp. A date-only label is not an export timestamp."""
    if not isinstance(moment, str) or len(moment) < 16 or moment[10] not in "T ":
        raise ValueError("expected a timestamp")
    if moment.endswith("Z"):
        moment = moment[:-1] + "+00:00"
    value = dt.datetime.fromisoformat(moment)
    if value.tzinfo is None:
        raise ValueError("missing UTC offset")
    return value.astimezone(ZoneInfo(zone)).date().isoformat()


def export_check(days, *, exported_at=None, day_limit=None):
    """Use independent evidence, never the last event to infer the export time."""
    upper = business_day(exported_at) if exported_at is not None else None
    limits = [_day(x) for x in (upper, day_limit) if x is not None]
    dates = [_day(d) for d in days if d]
    if limits and any(d > min(limits) for d in dates):
        return "contradiction"
    return "verified" if upper else "time unknown"


def identity_tokens(unit, changes):
    """Include old and new keys when looking for possible owners of a line."""
    keys = {("unit", normalise_unit(unit))}
    for name, old, new in changes:
        if name in ("unit", "vin") and normalise_unit(old) != normalise_unit(new):
            keys.update((name, normalise_unit(v)) for v in (old, new))
    return frozenset((k, v) for k, v in keys if v)


def unknown_effect(triples):
    """Use the parser review rule. Unknown fields need not be identifiers."""
    return Event("update", unrecognised=tuple(triples)).needs_review


def _ends(state: tuple, lines: Counter, keys: tuple) -> set:
    """Every state that can be reached by applying each line exactly once, in any admissible order."""
    seen, ends, stack = set(), set(), [(state, tuple(sorted(lines.items(), key=repr)))]
    while stack:
        current, left = stack.pop()
        if (current, left) in seen:
            continue
        seen.add((current, left))
        if not left:
            ends.add(current)
            continue
        for position, (line, times) in enumerate(left):
            if all(current[keys.index(name)] == old for name, old, _ in line):
                after = list(current)
                for name, _, new in line:
                    after[keys.index(name)] = new
                rest = left[:position] + (((line, times - 1),) if times > 1 else ()) + left[position + 1:]
                stack.append((tuple(after), rest))
    return ends


def replay(start, lines):
    """Apply normalised (date, changes) pairs. A change is (field, old, new).

    A known empty value may be represented by None. A missing field is
    unavailable. Hold unreadable or unattributed events upstream.
    Up to ten changing rows per day are searched. A no-op diagnostic
    checks if the row could fit anywhere on a valid path for that day.
    It never selects a path or changes the replayed state.
    """
    keys = tuple(start)
    state = tuple(start.values())
    moved, days, unchanged, diagnostics = set(), {}, {}, {}
    for position, (day, changes) in enumerate(lines):
        _day(day)
        line = tuple(tuple(change) for change in changes)
        duplicate = len({name for name, _, _ in line}) != len(line)
        todo = days.setdefault(day, Counter())
        if any(old != new for _, old, new in line):
            if duplicate:
                return {"reached": False, "code": "repeated field", "day": day}
            todo[line] += 1
        else:
            diagnostics[position] = "unknown"
            if not duplicate:
                unchanged.setdefault(day, {}).setdefault(line, []).append(position)
    for day, todo in sorted(days.items()):
        problem = None
        if sum(todo.values()) > MAX_LINES_PER_DAY:
            problem = "search limit"
        elif any(name not in start for line in todo for name, _, _ in line):
            problem = "missing field"
        else:
            ends = _ends(state, todo, keys)
            if len(ends) != 1:
                problem = "several ends" if ends else "no order"
        if problem:
            return {"reached": False, "code": problem, "day": day, "noop_checks": diagnostics}
        for row, positions in unchanged.get(day, {}).items():
            if not row or any(name not in start for name, _, _ in row):
                continue
            possible = _ends(state, todo + Counter([row]), keys)
            for position in positions:
                diagnostics[position] = "compatible" if possible else "conflict"
        (state,) = ends
        moved |= {name for line in todo for name, old, new in line if old != new}
    return {"reached": True, "state": dict(zip(keys, state)), "moved": moved, "noop_checks": diagnostics}
