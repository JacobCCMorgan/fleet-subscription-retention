"""Read one fixed roster at comparable cutoffs using the existing joint matching policy."""
from dataclasses import dataclass

from ..boundary import boundary
from ..changelog import normalise_org
from ..exchange import _canonical, classify_cohort_with_exchanges
from ..rules import _day, _status, covered_through, find, maturity_day, observed
from ..scoring import first_complete_list
from .roster import Roster


@dataclass(frozen=True)
class Trace:
    """Whole, jointly attributed status edits (old, new) on the assumed day.

    Earlier edits are dated (day, old, new). The following day's first
    independent status can contradict the endpoint but cannot select a path.
    """
    edits: tuple[tuple[str, str], ...]
    unique: bool
    earlier: tuple[tuple[str, str, str], ...] = ()
    next_start: str | None = None


@dataclass(frozen=True)
class DayEnd:
    day: str
    traces: dict[str, Trace]


@dataclass(frozen=True)
class Reading:
    key: str
    org: str
    mode: str
    snapshot: str | None
    through: str | None
    outcome: str
    reason: str
    flags: tuple[str, ...]
    match: str
    boundary_check: str


def _status_value(text):
    if not text or _status({"status": text}) != text:
        raise ValueError("expected a normalised status transition")
    return text


def _rewind(row, trace, day):
    if trace.unique is not True or not trace.edits:
        return None, "insufficient attribution"
    if not row["status"]:
        return None, "missing boundary status"
    earlier = []
    for when, before, after in trace.earlier:
        if _day(when) >= _day(day):
            raise ValueError("earlier evidence must precede the assumed day")
        earlier.append((when, [("status", _status_value(before), _status_value(after))]))
    lines = [[("status", _status_value(a), _status_value(b))] for a, b in trace.edits]
    result = boundary({"status": _status(row)}, lines, earlier=earlier)
    code = result["code"]
    if code != "adopt":
        return None, code
    if len(result["starts"]) != 1 or any(cut != len(order) for order, cut in result["solutions"]):
        return None, "ambiguous cut"
    if trace.next_start is not None and _status_value(trace.next_start) != _status(row):
        return None, "next-day conflict"
    return dict(row, **result["starts"][0]), "reversed to day start"


def _evaluate(roster, day, rows, groups, traces):
    if not isinstance(rows, (tuple, list)) or not rows:
        raise ValueError("expected a complete nonempty snapshot")
    later = []
    incomplete = set()
    for raw in rows:
        row = _canonical(raw)
        if not row["org"]:
            raise ValueError("missing snapshot organisation")
        # Preserve physical claims even on incomplete rows. Never score a
        # placeholder as evidence of closure or of a successful renewal.
        if not {"status", "expiry", "returned"} <= raw.keys() or raw.get("status") is None:
            incomplete.add(id(row))
            if raw.get("status") is None:
                row["status"] = "suspended"
        later.append(row)
    bases = [_canonical(m.row()) for m in roster.members]
    results = classify_cohort_with_exchanges(bases, later, day, groups, roster.day.isoformat())
    output = {}
    for member, base, result in zip(roster.members, bases, results):
        reason, flags = result["outcome"], result["flags"]
        matched = find(base, later)[0]
        check = "unchanged"
        if reason.startswith("pending: pairing") or result["exchange"] is not None:
            check = "identity hold"
        elif id(matched) in incomplete:
            reason, flags, check = "pending: incomplete row", [], "missing evidence"
        elif member.key in traces:
            restored, check = _rewind(matched, traces[member.key], day)
            if restored is not None:
                matched = restored
                reason, flags = observed(base, matched, result["found_by"])
        if reason == "not renewed":
            if "old device closed" in flags:
                reason = "not renewed: old device closed"
            elif "ended early" in flags:
                reason = "not renewed: ended early"
            elif matched.get("returned"):
                reason = "not renewed: returned"
            else:
                reason = "not renewed: " + (_status(matched) or "blank status")
        output[member.key] = (reason, tuple(sorted(flags)), result["found_by"], check)
    return output


def compare(roster: Roster, snapshots, *, exchanges=(), conditional: DayEnd | None = None):
    """Supply all verified lists by ISO business day and assessed exchange evidence.

    The common and individual readings cover the day before their chosen
    snapshot. A conditional reading assumes the common list was taken at
    day end and attempts a status-only reversal to the same coverage date.
    Failed reversals retain the original decision with a diagnostic.
    """
    if not roster.members or any(normalise_org(m.org) != m.org for m in roster.members):
        raise ValueError("expected a nonempty roster with canonical organisation keys")
    if not isinstance(snapshots, dict):
        raise ValueError("expected snapshots by business day")
    common = first_complete_list(roster.month, snapshots)
    modes = ("common", "individual")
    if conditional is not None:
        if not common or conditional.day != common:
            raise ValueError("the day-end assumption must name the common snapshot")
        if conditional.traces.keys() - {m.key for m in roster.members}:
            raise ValueError("trace outside roster")
        modes += ("conditional",)
    groups = tuple(exchanges)
    cache, cuts = {}, {}
    for mode in modes:
        readings = []
        for member in roster.members:
            day = common
            if mode == "individual":
                mature = maturity_day(member.expiry.isoformat())
                day = min((d for d in snapshots if covered_through(d) >= mature), default=None)
            if day is None:
                readings.append(Reading(member.key, member.org, mode, None, None, "immature",
                                        "awaiting coverage", (), "not read", "not read"))
                continue
            index = (day, mode == "conditional")
            if index not in cache:
                traces = conditional.traces if index[1] else {}
                cache[index] = _evaluate(roster, day, snapshots[day], groups, traces)
            reason, flags, match, check = cache[index][member.key]
            readings.append(Reading(member.key, member.org, mode, day, covered_through(day).isoformat(),
                                    reason.split(":")[0], reason, flags, match, check))
        cuts[mode] = tuple(readings)
    return cuts
