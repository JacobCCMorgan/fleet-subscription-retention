"""Outcome of one subscription between two list snapshots.

A subscription is one row of a list snapshot: one organisation, one truck, one device, one contract term. A renewal does
not add a row; it moves the expiry date of the same row. The outcome of a subscription is read from a later snapshot
by one function, `classify`, in a fixed order. Everything that cannot be decided from the two snapshots is held as
"pending" with its reason; nothing is spread over the other classes.

A row is a mapping of normalised fields. The base needs expiry. A matched row needs an explicit status field.
    org, unit, vin, serial, status, expiry, returned, contract, current_generation
Dates are ISO strings (YYYY-MM-DD). `status` is one of active, inactive, deleted, unpaid, suspended, or empty.
`current_generation` is True when the row's device is of the generation currently sold, False when it is an older
generation, and absent when the snapshot does not say. Absent is not read as older.
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Mapping

#: Days after the expiry date before an outcome is read. An analysis assumption, not a contractual term.
GRACE_DAYS = 30
#: An expiry moved by at least this many days counts as a new term.
RENEW_MIN_DAYS = 300
PENDING_STATUS = ("unpaid", "suspended")
BLANK_STATUS = ("", "none")
DECIDED = ("renewed", "not renewed")
PLACEHOLDERS = frozenset({"n/a", "n.a.", "null", "none", "unknown", "not available", "-", "--", "?"})


def _day(value: str) -> dt.date:
    if not isinstance(value, str) or len(value) != 10:
        raise ValueError("expected YYYY-MM-DD")
    parsed = dt.date.fromisoformat(value)
    if parsed.isoformat() != value:
        raise ValueError("expected YYYY-MM-DD")
    return parsed


def _status(row) -> str:
    if "status" not in row:
        raise ValueError("missing status column")
    value = row["status"]
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ValueError("status must be text or null")
    status = value.strip().lower()
    if status not in ("active", "inactive", "deleted", *PENDING_STATUS, *BLANK_STATUS):
        raise ValueError("unknown status")
    return status


def _validate(row):
    if not isinstance(row, Mapping):
        raise ValueError("expected a normalised row")
    if row.keys() - {"org", "vin", "unit", "serial", "status", "expiry", "returned", "contract", "current_generation"}:
        raise ValueError("use the normalised schema only")
    for name in ("org", "vin", "unit", "serial"):
        key = row.get(name)
        if key is not None and (not isinstance(key, str) or key.strip() != key):
            raise ValueError("identity keys must be trimmed text or null")
        if key and key.casefold() in PLACEHOLDERS:
            raise ValueError("placeholder identity key")
    for name in ("expiry", "returned", "contract"):
        if row.get(name) not in (None, ""):
            _day(row[name])
    # Canonical ISO dates are ordered chronologically by their text representation.
    if row.get("contract") and row.get("expiry") and row["contract"] > row["expiry"]:
        raise ValueError("the original contract date cannot follow expiry")
    generation = row.get("current_generation")
    if generation is not None and type(generation) is not bool:
        raise ValueError("device generation must be a boolean or null")
    if "status" in row:
        _status(row)
    return row


def maturity_day(expiry: str) -> dt.date:
    """The first day on which the outcome of a subscription expiring on `expiry` may be read."""
    return _day(expiry) + dt.timedelta(days=GRACE_DAYS)


def covered_through(list_day: str) -> dt.date:
    """A snapshot taken on a day shows the state at the end of the day before."""
    return _day(list_day) - dt.timedelta(days=1)


def _agreement(base, row) -> list[str]:
    """What on a doubtful row speaks for it being the same truck. Evidence for a reviewer, never a decision."""
    found = []
    if base.get("serial") and row.get("serial") == base["serial"]:
        found.append("serial agrees")
    if base.get("unit") and row.get("unit") == base["unit"]:
        found.append("unit number agrees")
    if base.get("contract") and row.get("contract") == base["contract"]:
        found.append("contract date agrees")
    a, b = base.get("vin") or "", row.get("vin") or ""
    if len(a) == 17 and len(b) == 17:
        differing = sum(x != y for x, y in zip(a, b))
        if 0 < differing <= 2:
            found.append(f"VIN differs in {differing} of 17 characters")
    if a and not b:
        found.append("the later row has no VIN")
    return found


def _evidence(base, rows) -> list[str]:
    return sorted({e for r in rows for e in _agreement(base, r)})


def find(base, later_rows):
    """The same truck on a later snapshot. Returns (row or None, how, evidence).

    A base row with a VIN is paired only by organisation and VIN. Without a VIN it is paired by organisation and unit
    number; without either, by organisation and serial. Rows of other organisations are never considered. When the
    VIN of the base row is not on the later snapshot, a row with the same unit number or serial is a doubt for a
    reviewer: it is not paired, and what speaks for it is returned as evidence. A row without an organisation is not
    paired at all: two rows that both lack one do not share one.
    """
    if not isinstance(later_rows, (list, tuple)):
        raise ValueError("the snapshot must be a reusable list or tuple")
    _validate(base)
    if not base.get("org"):
        return None, "the row has no organisation", []
    same_org = [r for r in later_rows if _validate(r).get("org") == base["org"]]
    if base.get("vin"):
        by_vin = [r for r in same_org if r.get("vin") == base["vin"]]
        if len(by_vin) == 1:
            return by_vin[0], "organisation + VIN", []
        if len(by_vin) > 1:
            return None, "several rows by organisation + VIN", []
        by_unit = [r for r in same_org if base.get("unit") and r.get("unit") == base["unit"]]
        if by_unit:
            many = "a row" if len(by_unit) == 1 else "several rows"
            missing = sum(not candidate.get("vin") for candidate in by_unit)
            reason = "another VIN"
            if missing:
                reason = "no VIN" if missing == len(by_unit) else "missing or different VINs"
            return None, f"VIN not found; same unit number on {many} with {reason}", _evidence(base, by_unit)
        by_serial = [r for r in same_org if base.get("serial") and r.get("serial") == base["serial"]]
        if by_serial:
            if any(not candidate.get("vin") for candidate in by_serial):
                return None, "same serial, at least one candidate has no VIN", _evidence(base, by_serial)
            return None, "same organisation and serial, other VIN and unit number", _evidence(base, by_serial)
        return None, "not found in the organisation", []
    if base.get("unit"):
        by_unit = [r for r in same_org if r.get("unit") == base["unit"]]
        if len(by_unit) == 1:
            return by_unit[0], "organisation + unit (the row has no VIN)", []
        if len(by_unit) > 1:
            return None, "several rows by organisation + unit", []
        by_serial = [r for r in same_org if base.get("serial") and r.get("serial") == base["serial"]]
        if by_serial:
            return None, "same organisation and serial, other unit number (the row has no VIN)", _evidence(base, by_serial)
        return None, "not found in the organisation", []
    by_serial = [r for r in same_org if base.get("serial") and r.get("serial") == base["serial"]]
    if len(by_serial) == 1:
        return by_serial[0], "organisation + serial (the row has no VIN and no unit number)", []
    return None, ("several rows by organisation + serial" if len(by_serial) > 1 else "not found in the organisation"), []


def observed(base, row, how: str):
    """What the later row shows, ignoring maturity. Returns (class, flags). The order is the rule.

    1. no paired row                                  -> pending: pairing
    2. unpaid or suspended                            -> pending: that status
    3. expiry moved by RENEW_MIN_DAYS or more         -> renewed when active, otherwise pending: contradiction
    4. expiry moved by fewer days                     -> extended (reported on its own)
    5. inactive on a current-generation device        -> pending (neither a closed old device nor a customer who left)
    6. inactive, device generation not known          -> pending (it cannot be called an old device)
    7. returned, deleted, inactive or without status  -> not renewed
    8. anything else                                  -> pending: expired but still active
    A changed device serial is only a flag; a swap alone never decides an outcome.
    """
    flags = set()
    if row is None:
        return f"pending: pairing ({how})", flags
    if base.get("serial") and row.get("serial") and row["serial"] != base["serial"]:
        flags.add("device changed")
    status = _status(row)
    if status in PENDING_STATUS:
        return f"pending: {status}", flags
    moved = (_day(row["expiry"]) - _day(base["expiry"])).days if row.get("expiry") else None
    if moved is not None and moved >= RENEW_MIN_DAYS:
        if row.get("returned"):
            flags.add("return date present")
        return ("renewed" if status == "active" else "pending: contradiction (extended, not active)"), flags
    if moved is not None and 0 < moved < RENEW_MIN_DAYS:
        return "extended", flags
    if status == "inactive" and row.get("current_generation") is not False:
        if row.get("returned"):
            flags.add("return date present")
        if row.get("current_generation") is True:
            return "pending: inactive on a current-generation device", flags
        return "pending: inactive, device generation not known", flags
    if row.get("returned") or status in ("deleted", "inactive") or status in BLANK_STATUS:
        if row.get("returned") and row["returned"] < base["expiry"]:
            flags.add("ended early")
        if status == "inactive":
            flags.add("old device closed")
        if status in BLANK_STATUS:
            flags.add("status blank")
        return "not renewed", flags
    if moved is None:
        return "pending: missing expiry", flags
    if moved < 0:
        return "pending: expiry moved backwards", flags
    return "pending: expired but still active", flags


def classify(base, later_rows, list_day: str) -> dict:
    """Outcome of one subscription on one later snapshot.

    A subscription that has not matured on that snapshot is never scored: its outcome is "immature", and what the
    snapshot shows at that moment is kept under "observed".
    """
    _validate(base)
    maturity = maturity_day(base.get("expiry"))
    row, how, evidence = find(base, later_rows)
    what, flags = observed(base, row, how)
    mature = maturity <= covered_through(list_day)
    return {
        "outcome": what if mature else "immature",
        "observed": what,
        "flags": sorted(flags),
        "mature": mature,
        "found_by": how,
        "evidence": evidence,
    }
