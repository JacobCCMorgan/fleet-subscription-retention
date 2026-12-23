"""Assess vehicle exchanges on record without equating a transfer with a renewal.

A retirement and a creation on the same day under the same logged organisation
are a candidate exchange. By default, hold the subscription. The alternative
policy follows the subscription only if every check in continuation succeeds.
The ordinary status, expiry and maturity rules still decide the outcome.
A return on the retired unit is context. Equipment can come back after a
vehicle change. A return neither proves a transfer nor ends it by itself.
A different device still fails the serial check for automatic continuation.

Use classify_cohort_with_exchanges before counting outcomes. Independent calls
for one subscription have no way to detect a competing claim from another.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Mapping

from .changelog import clean_org, exchange_groups, normalise_org, normalise_unit, organisations_named
from .continuity import assess, verified_rows
from .cohort import _identity
from .rules import RENEW_MIN_DAYS, _day, _status, _validate, classify, covered_through, find, observed

HELD = "pending: vehicle exchange on record"
POLICIES = ("hold", "continue when proven")
_UNDATED = "the exchange record has no date"
_CONTINUED = "identity continued to the created unit"
_CONFLICT = "multiple subscriptions claim the same later row"


def exchange_groups_from_exports(exports, dialect, need_from, need_through, *, limit=None, exported_on=None,
                                 no_activity_days=(), require_export_days=False, max_gap_days=None, accepted_gaps=()):
    """Build groups for a fully assessed interval, keeping undated rows for holds only.

    Supply the whole required interval, from the base snapshot day through the
    day before the later snapshot. A blocked chain cannot support classification.
    Keep missing identifiers and unreadable descriptions in a separate private
    review queue. This function cannot assign them to individual subscriptions.
    Undated records can recur across exports. Never count them as events.
    """
    copies = [[tuple(row) if not isinstance(row, (str, bytes, Mapping)) else row for row in rows]
              for rows in exports]
    days = None if exported_on is None else list(exported_on)
    status = assess(copies, need_from, need_through, limit, days, no_activity_days,
                    require_export_days, max_gap_days, accepted_gaps)
    if not status["ready"]:
        raise ValueError("the requested exchange interval is not verified")
    checked = verified_rows(copies, limit, days)
    rows = [row for row in checked.elements() if need_from <= row[1] <= need_through]
    rows.extend(row for export in copies for row in export if row[1] in (None, ""))
    return exchange_groups(rows, dialect)


def _units(group, side):
    units = group.get(side)
    if not isinstance(units, (list, tuple)):
        raise ValueError("expected lists or tuples of retired and created units")
    return [normalise_unit(unit) for unit in units]


def _exchange_day(group):
    if not isinstance(group, Mapping):
        raise ValueError("expected an exchange group")
    day = group.get("day")
    return None if day in (None, "") else _day(day)


def touching(base, groups, base_list_day: str, list_day: str) -> list:
    """Groups on days when the base unit was retired under its logged name.

    Exclude days already reflected in the base snapshot and days not yet
    visible to the later snapshot. Keep undated evidence for a hold only.
    Keep all fragments of a matching day to avoid treating a split group as
    evidence for a unique exchange.
    """
    first, last = covered_through(base_list_day), covered_through(list_day)
    if first >= last:
        raise ValueError("the later snapshot must follow the base snapshot")
    name, unit = clean_org(base.get("org")), normalise_unit(base.get("unit"))
    if not name or not unit:
        return []
    by_day = defaultdict(list)
    retirements = set()
    for group in groups:
        day = _exchange_day(group)
        if day is not None and not first < day <= last:
            continue
        if normalise_org(group.get("org")) != name:
            continue
        by_day[day].append(group)
        if unit in _units(group, "out"):
            retirements.add(day)
    return [group for day, parts in by_day.items() if day in retirements for group in parts]


def continuation(base, group, later_rows):
    """Return (created row or None, reason, evidence) for one candidate group.

    The caller establishes the snapshot window via touching. Require a dated
    exchange, one organisation, one retirement and one distinct creation.
    The unique later match for the base VIN must carry the retired unit, be
    explicitly inactive or deleted and retain the original expiry. Require
    the same serial and contract date on exactly one created unit and no
    other active use of that serial. Capture a one-pass snapshot once.
    """
    if _exchange_day(group) is None:
        return None, _UNDATED, []
    _validate(base)
    later_rows = tuple(_validate(row) for row in later_rows)
    org = normalise_org(base.get("org"))
    name = normalise_org(group.get("org"))
    if not org or not name or name != clean_org(org) or organisations_named(name, later_rows) != {org}:
        return None, "the logged name does not stand for exactly this organisation", []
    retired, created = _units(group, "out"), _units(group, "in")
    if not retired or not created:
        return None, "the exchange is missing a retirement or creation", []
    if len(retired) != 1 or len(created) != 1:
        return None, "more than one truck exchanged that day", []
    if not retired[0] or not created[0] or retired[0] == created[0]:
        return None, "the exchange needs two distinct nonempty unit numbers", []
    if normalise_unit(base.get("unit")) != retired[0]:
        return None, "the retirement does not identify the base unit", []
    same_org = [r for r in later_rows if normalise_org(r.get("org")) == org]
    old = [r for r in same_org if normalise_unit(base.get("vin")) and r.get("vin") == base["vin"]]
    if len(old) != 1:
        return None, "the VIN of the base row is not on exactly one later row", []
    old = old[0]
    if normalise_unit(old.get("unit")) != retired[0]:
        return None, "the retired unit number is not on the row with the base VIN", []
    if any(r is not old and normalise_unit(r.get("unit")) == retired[0] for r in same_org):
        return None, "the retired unit number identifies several rows", []
    status = _status(old)
    if status == "active":
        return None, "the retired truck is still active", []
    if status not in ("inactive", "deleted"):
        return None, "the retired truck has no confirmed closure status", []
    if not old.get("expiry") or not base.get("expiry"):
        return None, "the expiry of the retired truck is not known", []
    if (_day(old["expiry"]) - _day(base["expiry"])).days >= RENEW_MIN_DAYS:
        return None, "the retired truck was itself extended", []
    if old["expiry"] != base["expiry"]:
        return None, "the expiry of the retired truck was changed", []
    new = [r for r in same_org if normalise_unit(r.get("unit")) == created[0] and r is not old]
    if len(new) != 1:
        return None, "the created unit number is not on exactly one other later row", []
    new = new[0]
    evidence = []
    if normalise_unit(base.get("serial")) and new.get("serial") == base["serial"]:
        evidence.append("serial agrees")
    if base.get("contract") and new.get("contract") == base["contract"]:
        evidence.append("contract date agrees")
    if len(evidence) != 2:
        return None, "serial and contract date do not both agree with the created row", evidence
    if any(r is not new and r.get("serial") == base["serial"] and _status(r) == "active" for r in later_rows):
        return None, "the device is also on another active row", evidence
    return new, "vehicle exchange on record; VIN, serial and contract date traced", evidence


def _other_record(group, groups, unit, first, last):
    """A second creation or a retirement on or after creation breaks the trace.

    An earlier retirement alone is consistent with reuse of a unit number.
    """
    created = _exchange_day(group)
    name = normalise_org(group["org"])
    for other in groups:
        if other is group or normalise_org(other.get("org")) != name:
            continue
        day = _exchange_day(other)
        if day is not None and not first < day <= last:
            continue
        if unit in _units(other, "in") or ((day is None or day >= created) and unit in _units(other, "out")):
            return True
    return False


def _apply_exchange(result, base, later_rows, groups, policy, base_list_day, list_day):
    """Update one decision and return the destination to check for competing claims."""
    touched = touching(base, groups, base_list_day, list_day)
    result["snapshot_only"] = result["outcome"]
    result["exchange"] = None
    if not touched:
        return None
    context = {"vehicle exchange on record"}
    if normalise_unit(base.get("vin")):
        org = normalise_org(base.get("org"))
        old = [r for r in later_rows if r.get("vin") == base["vin"] and normalise_org(r.get("org")) == org]
        if (len(old) == 1 and old[0].get("returned") and _status(old[0]) in ("inactive", "deleted")
                and normalise_unit(old[0].get("unit")) == normalise_unit(base.get("unit"))):
            context.add("return date on retired unit")
    result["flags"] = sorted(set(result["flags"]) | context)
    claim = None
    if any(_exchange_day(group) is None for group in touched):
        reason = _UNDATED
    elif len(touched) > 1:
        if len({group["day"] for group in touched}) > 1:
            reason = "the unit was retired by exchange on more than one day"
        else:
            reason = "multiple exchange groups for the same organisation that day"
    else:
        new, reason, evidence = continuation(base, touched[0], later_rows)
        # A traceable destination competes under either policy. Its use for
        # scoring requires a separate decision, even when the trace is clean.
        claim = new
        if new is not None and _other_record(touched[0], groups, normalise_unit(new["unit"]),
                                             covered_through(base_list_day), covered_through(list_day)):
            reason, new = "the created unit has conflicting exchange records", None
        if policy == "continue when proven" and new is not None:
            what, flags = observed(base, new, reason)
            result.update(observed=what, outcome=what if result["mature"] else "immature",
                          found_by=reason, evidence=evidence, exchange=reason,
                          flags=sorted(flags | context | {_CONTINUED}))
            return new
    result.update(exchange=reason, observed=HELD, outcome=HELD if result["mature"] else "immature")
    return claim


def classify_with_exchanges(base, later_rows, list_day: str, groups, base_list_day: str, policy: str = "hold") -> dict:
    """Diagnose a single normalised subscription. Never aggregate these independent results.

    The snapshot_only field retains the original snapshot classification.
    Use classify_cohort_with_exchanges to check competing claims before aggregation.
    """
    if policy not in POLICIES:
        raise ValueError(f"unknown policy; expected one of {POLICIES}")
    result = classify(base, later_rows, list_day)
    _apply_exchange(result, base, later_rows, tuple(groups), policy, base_list_day, list_day)
    return result


def _canonical(row):
    """Prepare a private copy for both snapshot and log matching."""
    _validate(row)
    if any(row.get(key) and not normalise_unit(row[key]) for key in ("org", "unit", "vin", "serial")):
        raise ValueError("placeholder identity key")
    return dict(row, org=normalise_org(row.get("org")), unit=normalise_unit(row.get("unit")))


def classify_cohort_with_exchanges(cohort, later_rows, list_day: str, groups, base_list_day: str,
                                   policy: str = "hold") -> list[dict]:
    """Classify an entire preselected cohort in input order, with a joint claim check.

    Supply the complete cohort and later snapshot, not chunks. Compare canonical
    organisation and unit keys without merging physical rows. An exchange cannot
    override a contested snapshot match. Also hold all competing claims on the
    same destination, including ordinary matches without an exchange. Both
    policies check traced destinations, even those disputed by another record.
    Only the continuation policy can score a transfer. The exchange field
    describes the individual trace before conflict checks. Use outcome for
    the joint decision. A retired-unit return flag requires a unique VIN
    match in the organisation and the same unit number. The caller still
    selects the applicable dates and excludes immature outcomes.
    """
    if policy not in POLICIES:
        raise ValueError(f"unknown policy; expected one of {POLICIES}")
    if not isinstance(cohort, (list, tuple)) or not cohort:
        raise ValueError("expected a nonempty cohort list or tuple")
    if not isinstance(later_rows, (list, tuple)) or not later_rows:
        raise ValueError("expected a nonempty later snapshot list or tuple")
    bases = [_canonical(row) for row in cohort]
    if len({_identity(row) for row in bases}) != len(bases):
        raise ValueError("duplicate identity in the base cohort")
    later = [_canonical(row) for row in later_rows]
    by_org = defaultdict(list)
    for row in later:
        _status(row)
        by_org[row["org"]].append(row)
    groups = tuple(groups)
    decisions = []
    # Snapshot counts protect the independent snapshot-only result. For the
    # joint decision, count distinct subscriptions across both routes. A hold
    # on one route does not release the other route's claim.
    initial = Counter()
    owners = defaultdict(set)
    for index, base in enumerate(bases):
        candidates = by_org[base["org"]]
        row = find(base, candidates)[0]
        result = classify(base, candidates, list_day)
        destination = _apply_exchange(result, base, later, groups, policy, base_list_day, list_day)
        if result["exchange"] is None:
            destination = row
        if row is not None:
            initial[id(row)] += 1
        for claim in (row, destination):
            if claim is not None:
                owners[id(claim)].add(index)
        decisions.append((result, row, destination))

    for result, row, destination in decisions:
        if any(len(owners[id(claim)]) > 1 for claim in (row, destination) if claim is not None):
            held = f"pending: pairing ({_CONFLICT})"
            if initial[id(row)] > 1 and result["mature"]:
                result["snapshot_only"] = held
            flags = set(result["flags"]) - {_CONTINUED}
            result.update(observed=held, outcome=held if result["mature"] else "immature",
                          flags=sorted(flags | {_CONFLICT}), found_by=_CONFLICT, evidence=[])
    return [result for result, _, _ in decisions]
