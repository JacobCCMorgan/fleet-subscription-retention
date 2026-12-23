"""Reading a back-office change log.

A change-log row is (operator, day, description, organisation as logged). Dates are ISO strings. When grouping,
None and the empty string both mean undated. Raw whole rows always retain their original values. Rows have
no time of day and no row id, and the same whole row can legitimately occur more than once.

Three things are kept apart because they are easy to confuse:
  * rows       - what an export holds, with repeats;
  * whole rows - distinct (operator, day, description, organisation) tuples, each with a multiplicity;
  * events     - what happened in the business. One event can be written as two rows (a truck leaving one side and
                 arriving on the other), and neither row count is an event count.

How a back office words its lines is described by a `Dialect`. This package ships none: the wording belongs to the
system that wrote the log. The tests use an invented dialect.

A dialect has to name every field label it wants read. A label that it neither renames, nor lists as ignored, and
that is not one of the names in `FIELDS`, is not guessed at: the change is kept apart as unrecognised, with its
values. Unreadable fragments are kept without a field label. Hold affected subscriptions for unreadable text or
a change in an unknown field. Equal before and after values alone do not establish a change. Keep source text private.
"""
from __future__ import annotations

import re
import string
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from .rules import PLACEHOLDERS, _day

Row = tuple  # (operator, day, description, organisation as logged)

#: The field names an update line is read into. `unit` and `vin` identify a truck; `expiry`, `status` and `returned`
#: decide an outcome; `serial` is the device.
FIELDS = ("expiry", "status", "returned", "unit", "vin", "serial")
IDENTITY_FIELDS = ("unit", "vin")
DECISION_FIELDS = ("expiry", "status", "returned")


@dataclass(frozen=True)
class Dialect:
    """Line patterns of one change log. Every pattern is matched against the description of a row."""

    update: re.Pattern            # one vehicle record edited; groups: unit, changes
    change: re.Pattern            # one field inside `changes`; groups: field, old, new
    exchange_out: re.Pattern      # a unit retired by a vehicle exchange; group: unit
    exchange_in: re.Pattern       # a unit created by a vehicle exchange; group: unit
    transfer: re.Pattern          # a unit moved between organisations; groups: direction (out or in), unit
    old_device_closed: re.Pattern | None = None   # a line that records an old-generation device being closed; group: serial
    skip: re.Pattern | None = None                # rows that are never parsed (for example credential changes)
    fields: dict = field(default_factory=dict)    # field label as logged -> one of FIELDS
    ignored: tuple = ()                           # labels the caller knows and does not need (never part of a decision)
    absent: tuple = ("null", "undefined", "")     # how the log writes "no value"
    separators: str = ";"                        # punctuation allowed between field matches


@dataclass(frozen=True)
class Event:
    kind: str                     # update, exchange out, exchange in, transfer out, transfer in, old device closed, not parsed, other
    unit: str = ""
    changes: tuple = ()           # ((field, old, new), ...) of one line, fields named as in FIELDS; they took effect together
    serial: str = ""
    unrecognised: tuple = ()      # (label, old, new) for unknown labels or (None, None, text) for unreadable fragments

    @property
    def needs_review(self) -> bool:
        """Whether an unreadable fragment or an unknown field change needs review."""
        return any(label is None or old != new for label, old, new in self.unrecognised)

    @property
    def unparsed(self) -> tuple:
        """Unmatched fragments in written order. They also trigger the standard unrecognised-field check."""
        return tuple(text for label, _, text in self.unrecognised if label is None)


def _key(text: str | None) -> str:
    if text is None:
        return ""
    if not isinstance(text, str):
        raise ValueError("expected a text key or null")
    key = " ".join(text.split())
    if key.casefold() in PLACEHOLDERS or key.casefold() == "undefined":
        return ""
    return key.upper()


def normalise_unit(unit: str | None) -> str:
    """Use the same spacing and case for list and log unit numbers. A missing number never identifies a unit."""
    return _key(unit)


def normalise_org(name: str | None) -> str:
    """Uppercase and collapse spaces and tabs. Keep the full snapshot key, including any suffix.

    Unsupported characters require review before matching. Never infer aliases or use a number alone.
    """
    if isinstance(name, str) and re.search(r"[^\t -~]", name):
        raise ValueError("organisation keys require printable ASCII and tabs")
    return _key(name)


def parse(description: str, dialect: Dialect) -> Event:
    """One description as an event. A row matching `skip` is never looked into."""
    if dialect.skip is not None and dialect.skip.search(description):
        return Event("not parsed")
    m = dialect.update.match(description)
    if m:
        changes, unrecognised = [], []

        def retain_gap(text):
            fragment = text.strip(string.whitespace + dialect.separators)
            if fragment:
                unrecognised.append((None, None, fragment))

        body = m.group("changes")
        cursor = 0
        for c in dialect.change.finditer(body):
            retain_gap(body[cursor:c.start()])
            cursor = c.end()
            label = c.group("field").strip()
            old, new = (None if v.strip() in dialect.absent else v.strip() for v in (c.group("old"), c.group("new")))
            name = dialect.fields.get(label, label if label in FIELDS else None)
            if name in FIELDS:
                changes.append((name, old, new))
            elif label not in dialect.ignored:
                unrecognised.append((label, old, new))
        retain_gap(body[cursor:])
        retain_gap(description[m.end():])
        return Event("update", normalise_unit(m.group("unit")), tuple(changes), unrecognised=tuple(unrecognised))
    m = dialect.exchange_out.match(description)
    if m:
        return Event("exchange out", normalise_unit(m.group("unit")))
    m = dialect.exchange_in.match(description)
    if m:
        return Event("exchange in", normalise_unit(m.group("unit")))
    m = dialect.transfer.match(description)
    if m:
        return Event("transfer " + m.group("direction").lower(), normalise_unit(m.group("unit")))
    if dialect.old_device_closed is not None:
        m = dialect.old_device_closed.match(description)
        if m:
            return Event("old device closed", serial=_key(m.group("serial")))
    return Event("other")


def clean_org(name: str | None) -> str:
    """Project a snapshot key to the logged name. Remove only a final numeric or empty pair of parentheses.

    Hyphenated and alphanumeric suffixes are retained literally. Never apply this projection to the log side.
    """
    return _key(re.sub(r" *\( *[0-9]* *\)$", "", normalise_org(name)))


def organisations_named(org_as_logged: str | None, list_rows) -> set:
    """Return candidate source keys, including any literal key that conflicts with a projection.

    A literal key alone cannot override the one-way projection. A number or
    parenthesised identifier alone is insufficient evidence of a name.
    """
    name = normalise_org(org_as_logged)
    if not name or re.fullmatch(r"[0-9]+|\( *[0-9]* *\)", name):
        return set()
    keys = {normalise_org(row.get("org")) for row in list_rows}
    matches = {key for key in keys if clean_org(key) == name}
    if matches and name in keys:
        matches.add(name)
    return matches


def pair_log_line(org_as_logged: str | None, unit: str | None, list_rows):
    """Return (original row or None, reason). A one-pass snapshot is read once. Missing keys never match."""
    name, number = normalise_org(org_as_logged), normalise_unit(unit)
    if not name:
        return None, "the log line has no organisation"
    if not number:
        return None, "the log line has no unit number"
    rows = tuple(list_rows)
    orgs = organisations_named(name, rows)
    if not orgs:
        return None, "organisation not on the list"
    if len(orgs) > 1:
        return None, "the name stands for several organisations on the list"
    candidates = [r for r in rows if normalise_org(r.get("org")) in orgs and normalise_unit(r.get("unit")) == number]
    if len(candidates) == 1:
        return candidates[0], "organisation + unit"
    return None, ("several rows by organisation + unit" if candidates else "unit number not on the list for this organisation")


# ---- rows, whole rows -------------------------------------------------------------------------------------------------
def whole_rows(rows) -> Counter:
    """Each distinct whole row with the number of times the export holds it."""
    return Counter(tuple(r) for r in rows)


def union(exports) -> Counter:
    """Whole rows of several overlapping exports, each kept as often as the export that holds it most often.

    Two exports of the same period repeat each other, so adding them double counts; taking distinct rows loses real
    repeats. The largest multiplicity keeps every repeat that any single export shows.
    """
    merged: Counter = Counter()
    for rows in exports:
        for row, n in whole_rows(rows).items():
            merged[row] = max(merged[row], n)
    return merged


def count_units(exports, keep) -> dict:
    """Count selected rows in one pass per export. The predicate must depend only on the whole row."""
    sizes = []
    merged = Counter()
    for rows in exports:
        selected = Counter()
        for raw in rows:
            row = tuple(raw)
            if keep(row):
                selected[row] += 1
        sizes.append(sum(selected.values()))
        merged |= selected
    return {
        "rows per export": sizes,
        "distinct whole rows": len(merged),
        "rows keeping the largest multiplicity": sum(merged.values()),
    }


# ---- exchanges and transfers: rows -> candidate pairs -----------------------------------------------------------------
def _group_day(day: str | None) -> str:
    return "" if day in (None, "") else _day(day).isoformat()


def exchange_groups(rows, dialect: Dialect) -> list:
    """Vehicle-exchange rows grouped by (day, normalised logged name).

    Keep missing identifiers as empty strings so that group sizes include all rows. Missing dates and incomplete
    keys cannot justify a handover.

    A group with one retired and one created unit is one candidate pair. A larger group gives no pairing: the smaller
    side only bounds how many pairs there can be. A candidate pair is not proof that a subscription moved.
    """
    groups = defaultdict(lambda: {"out": [], "in": []})
    for row, n in union([rows]).items():
        event = parse(row[2], dialect)
        if event.kind in ("exchange out", "exchange in"):
            groups[(_group_day(row[1]), normalise_org(row[3]))]["out" if event.kind == "exchange out" else "in"] += [event.unit] * n
    return [{"day": day, "org": org, "out": sorted(g["out"]), "in": sorted(g["in"])} for (day, org), g in sorted(groups.items())]


def transfer_groups(rows, dialect: Dialect) -> list:
    """Transfer rows grouped by (day, unit number): the leaving side and the arriving side."""
    groups = defaultdict(lambda: {"out": [], "in": []})
    for row, n in union([rows]).items():
        event = parse(row[2], dialect)
        if event.kind in ("transfer out", "transfer in"):
            groups[(_group_day(row[1]), event.unit)][event.kind.split()[1]] += [normalise_org(row[3])] * n
    return [{"day": day, "unit": unit, "out": sorted(g["out"]), "in": sorted(g["in"])} for (day, unit), g in sorted(groups.items())]


def candidate_pairs(groups) -> dict:
    """Count structural slots, including incomplete keys. Never use this upper bound as a verified event count."""
    sizes = Counter()
    rows = pairs = 0
    for group in groups:
        left, right = len(group["out"]), len(group["in"])
        sizes[f"{left}+{right}"] += 1
        rows += left + right
        pairs += min(left, right)
    return {
        "groups": sum(sizes.values()),
        "rows": rows,
        "candidate pairs": pairs,
        "sizes": dict(sorted(sizes.items())),
    }
