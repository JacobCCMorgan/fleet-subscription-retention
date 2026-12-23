"""Test continuity of overlapping exports of the latest N change-log rows.

A complete day is a calendar day within an export's uncut range. A link
requires at least one nonempty complete day in common and exact agreement
on every shared complete day, including row multiplicities. Missing days
stay open unless covered completely and independently certified quiet.

A single export can establish coverage under the latest-N assumption,
but has no independent overlap check. Even multiple exports cannot detect
a row omitted by every copy. The caller supplies evidence for export dates
and quiet days. File names alone do not establish either fact.
"""
from __future__ import annotations

import datetime as dt
from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import zip_longest

from .rules import _day


def _dates(start: int, stop: int) -> list[str]:
    return [dt.date.fromordinal(n).isoformat() for n in range(start, stop)]


def calendar(first: str, last: str) -> list:
    """All calendar days from first to last, inclusive. Empty for a reversed range."""
    return _dates(_day(first).toordinal(), _day(last).toordinal() + 1)


def _check_limit(limit: int | None) -> None:
    if limit is not None and (type(limit) is not int or limit < 1):
        raise ValueError("the row limit must be a positive integer")


def _index(rows) -> tuple[int, dict[str, Counter]]:
    """Count every input once. Only rows with a valid date enter comparisons."""
    size = 0
    by_day = defaultdict(Counter)
    for row in rows:
        if isinstance(row, (str, bytes, dict)):
            raise ValueError("expected a four-field change-log row")
        try:
            fields = tuple(row)
        except TypeError as exc:
            raise ValueError("expected a four-field change-log row") from exc
        if len(fields) != 4:
            raise ValueError("expected a four-field change-log row")
        size += 1
        day = fields[1]
        if day is None or day == "":
            continue
        _day(day)
        try:
            by_day[day][fields] += 1
        except TypeError as exc:
            raise ValueError("expected scalar change-log fields") from exc
    return size, dict(by_day)


def dated_days(rows) -> list:
    """Distinct validated row dates, in calendar order."""
    return sorted(_index(rows)[1])


class _FutureRows(ValueError):
    def __init__(self, days):
        super().__init__("a row is dated after its export day")
        self.days = days


@dataclass(frozen=True)
class _Export:
    exported_on: str | None
    days: list[str]
    rows: dict[str, Counter]


def _export(rows, limit, exported_on) -> _Export:
    _check_limit(limit)
    if exported_on is not None:
        _day(exported_on)
    size, counts = _index(rows)
    if not counts:
        return _Export(exported_on, [], counts)
    if exported_on is not None:
        future = sorted(d for d in counts if d > exported_on)
        if future:
            raise _FutureRows(future)
    first = _day(min(counts)).toordinal()
    if limit is None or size >= limit:
        first += 1
    stop = _day(exported_on or max(counts)).toordinal()
    return _Export(exported_on, _dates(first, stop), counts)


def _chain(exports, limit, exported_on) -> list[_Export]:
    """Materialise once, rejecting a truncated or oversized export-day vector."""
    _check_limit(limit)
    if exported_on is None:
        return [_export(rows, limit, None) for rows in exports]
    chain = []
    missing = object()
    for rows, day in zip_longest(exports, exported_on, fillvalue=missing):
        if rows is missing or day is missing:
            raise ValueError("expected one export day per export")
        chain.append(_export(rows, limit, day))
    return chain


def complete_days(rows, limit: int | None = None, exported_on: str | None = None) -> list:
    """Drop the oldest day if the limit is unknown or reached, including undated rows.

    Stop before the export day, or before the newest row date if the export
    day is unknown. Include intervening calendar days even when empty.
    """
    return _export(rows, limit, exported_on).days


def link(older, newer, limit: int | None = None, older_exported_on: str | None = None,
         newer_exported_on: str | None = None) -> dict:
    """Compare two exports on all shared complete days, ignoring partial days."""
    return _compare(_export(older, limit, older_exported_on), _export(newer, limit, newer_exported_on))


def _compare(older: _Export, newer: _Export) -> dict:
    shared = sorted(set(older.days).intersection(newer.days))
    differing, without_a_row, identical = {}, [], []
    for day in shared:
        a = older.rows.get(day, Counter())
        b = newer.rows.get(day, Counter())
        if a != b:
            differing[day] = {"only in the older": sum((a - b).values()), "only in the newer": sum((b - a).values())}
        elif not a:
            without_a_row.append(day)
        else:
            identical.append(day)
    return {
        "shared complete days": shared,
        "days with identical rows and multiplicities": identical,
        "days that differ": differing,
        "shared days without a row in either": without_a_row,
        "linked": bool(identical) and not differing,
    }


def _reconcile(chain: list[_Export]) -> tuple[dict[str, Counter], set[str], dict[str, int]]:
    """Compare all complete copies, including exports that are not neighbours.

    A partial copy must fit every complete copy. For disputed days the
    intersection gives the multiplicity all complete copies can support.
    Never release any rows of such a day as verified.
    """
    whole, disputed = {}, set()
    for export in chain:
        for day in export.days:
            rows = export.rows.get(day, Counter())
            if day not in whole:
                whole[day] = rows
            elif whole[day] != rows:
                disputed.add(day)
                whole[day] = whole[day] & rows
    excess = Counter()
    for export in chain:
        for day in export.rows.keys() - set(export.days):
            if day in whole:
                extra = export.rows[day] - whole[day]
                if extra:
                    excess[day] += sum(extra.values())
    return whole, disputed, dict(sorted(excess.items()))


def partial_day_excess(exports, limit: int | None = None, exported_on=None) -> dict:
    """Count rows in partial copies beyond the multiplicity supported by all complete copies.

    Days with no complete copy have no comparator. They stay unverified.
    """
    return _reconcile(_chain(exports, limit, exported_on))[2]


def verified_rows(exports, limit: int | None = None, exported_on=None) -> Counter:
    """Return each row with its agreed multiplicity on uncontested complete days.

    Exclude undated rows, days held only partially, conflicting complete
    days and days contradicted by a partial copy. Call assess separately
    to verify that the whole required interval is ready.
    """
    whole, disputed, excess = _reconcile(_chain(exports, limit, exported_on))
    merged = Counter()
    for day, rows in whole.items():
        if day not in disputed and day not in excess:
            merged.update(rows)
    return merged


def coverage(exports, limit: int | None = None, exported_on=None, no_activity_days=()) -> dict:
    """Describe coverage, links and contradictions in the supplied export order.

    Supply one date per export, using None for unknown dates, or omit the
    date vector. A day held only partially is never certified by a quiet-day
    claim. A complete but empty day needs independent evidence of inactivity.
    """
    return _coverage(_chain(exports, limit, exported_on), no_activity_days)


def _coverage(chain: list[_Export], no_activity_days) -> dict:
    quiet = {_day(d).isoformat() for d in no_activity_days}
    whole, disputed, excess = _reconcile(chain)
    observed = {d for export in chain for d in export.rows}
    links = [_compare(a, b) for a, b in zip(chain, chain[1:])]
    span = calendar(min(whole), max(whole)) if whole else []
    never_complete = [d for d in span if d not in whole]
    observed_complete = {d for export in chain for d in export.days if d in export.rows}
    no_row = [d for d in span if d in whole and d not in observed_complete and d not in quiet]
    return {
        "complete days per export": [export.days for export in chain],
        "covered from": span[0] if span else None,
        "covered through": span[-1] if span else None,
        "links": links,
        "every neighbouring pair linked": all(pair["linked"] for pair in links) if links else None,
        "days no export holds completely": never_complete,
        "complete days without a row in any export": no_row,
        "rows on partial days beyond their complete day": excess,
        "disputed complete days": sorted(disputed),
        "days with rows despite reported no activity": sorted(quiet & observed),
        "days seen but never complete": sorted(never_complete + no_row),
    }


def _accepted_pairs(accepted_gaps) -> set[tuple[str, str]]:
    pairs = set()
    for pair in accepted_gaps:
        try:
            earlier, later = pair
        except (TypeError, ValueError) as exc:
            raise ValueError("an accepted gap requires two export dates") from exc
        if _day(earlier) >= _day(later):
            raise ValueError("accepted gap dates must be in ascending order")
        pairs.add((earlier, later))
    return pairs


def assess(exports, need_from: str, need_through: str, limit: int | None = None, exported_on=None, no_activity_days=(),
           require_export_days: bool = False, max_gap_days: int | None = None, accepted_gaps=()) -> dict:
    """Can the chain be relied on from need_from through need_through, inclusive?

    Each day must be complete, with rows or separate evidence of inactivity.
    Neighbours must be linked and no copy may contradict another. When every
    export date is known, check neighbours in chronological order. Requiring
    export dates or setting a gap limit blocks unknown dates. A reviewed
    pair may waive only the gap limit, never a coverage or consistency check.
    """
    needed = calendar(need_from, need_through)
    if not needed:
        raise ValueError("need_from cannot be later than need_through")
    if max_gap_days is not None and (type(max_gap_days) is not int or max_gap_days < 0):
        raise ValueError("the maximum gap must be a nonnegative integer")
    accepted = _accepted_pairs(accepted_gaps)
    blocking = []

    def block(days, reason, how):
        if days:
            blocking.append({"days": sorted(days), "reason": reason, "how to fill": how})

    def unavailable():
        return {"needed": [need_from, need_through], "ready": False, "blocking": blocking,
                "covered from": None, "covered through": None, "coverage": None}

    try:
        chain = _chain(exports, limit, exported_on)
    except _FutureRows as exc:
        block(exc.days, str(exc), "verify the export dates and row dates against the source")
        return unavailable()
    if any(export.exported_on is None for export in chain):
        if require_export_days or max_gap_days is not None:
            block(needed, "an export has no export day on record", "record the day each export was made on")
            return unavailable()
    else:
        chain.sort(key=lambda export: export.exported_on)
    days_given = [export.exported_on for export in chain] if exported_on is not None else []
    cov = _coverage(chain, no_activity_days)
    if not chain or cov["covered from"] is None:
        block(needed, "no export with a complete day", "export the change log")
    else:
        block([d for d in needed if d < cov["covered from"]], "before the first complete day of the oldest export",
              "ask the system owner for days that have rolled out of the export")
        block([d for d in needed if d > cov["covered through"]], "after the last complete day of the newest export",
              "export again once these days have ended")
        inside = set(needed)
        block([d for d in cov["days no export holds completely"] if d in inside], "no export holds the day completely",
              "ask the system owner to supply the missing days")
        block([d for d in cov["complete days without a row in any export"] if d in inside], "no row on the day in any export",
              "obtain independent evidence before passing the day as a day of no activity")
        block(cov["days with rows despite reported no activity"], "an export contradicts a claim of no activity",
              "verify the claim and the rows with the system owner")
        block(list(cov["rows on partial days beyond their complete day"]), "an export holds rows on a partial day that the complete day does not hold",
              "export again and compare the two copies, or ask the system owner")
        unresolved = set(cov["disputed complete days"])
        for number, pair in enumerate(cov["links"], start=1):
            if pair["days that differ"]:
                unresolved.difference_update(pair["days that differ"])
                block(list(pair["days that differ"]), f"exports {number} and {number + 1} hold different rows",
                      "export again and compare the two copies, or ask the system owner")
            elif not pair["linked"]:
                reason = "share no complete day" if not pair["shared complete days"] else "share only days without a row"
                block(pair["shared complete days"] or [need_from], f"exports {number} and {number + 1} {reason}",
                      "ask the system owner to check the days between exports")
        block(unresolved, "non-neighbouring exports hold different rows",
              "compare every complete copy of each disputed day with the source")
        if max_gap_days is not None:
            for number, (a, b) in enumerate(zip(days_given, days_given[1:]), start=1):
                apart = (_day(b) - _day(a)).days
                if apart > max_gap_days and (a, b) not in accepted:
                    block([b], f"exports {number} and {number + 1} were made {apart} days apart, more than the operating limit of {max_gap_days}",
                          "have the pair reviewed before passing the two export days as an accepted gap")
    return {"needed": [need_from, need_through], "ready": not blocking, "blocking": blocking,
            "covered from": cov["covered from"], "covered through": cov["covered through"], "coverage": cov,
            "export days in order": days_given}
