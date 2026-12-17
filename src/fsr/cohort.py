"""Score a preselected expiry cohort against a series of verified snapshots."""
from collections import Counter, defaultdict

from .rules import _day, _status, _validate, classify, find
from .scoring import first_complete_list, month_maturity_day, organisation


def _identity(row):
    _validate(row)
    if not row.get("org"):
        raise ValueError("each cohort member needs an organisation")
    for key in ("vin", "unit", "serial"):
        if row.get(key):
            return row["org"], key, row[key]
    raise ValueError("each cohort member needs a matching key")


def score_cohort(month, cohort, snapshots, *, expected_snapshot=None):
    """Return counts and per-row decisions in input order, or None until the whole month matures.

    Supply an independently validated, nonempty expiry cohort from a single earlier
    snapshot. Only complete, normalised later snapshots belong in the date mapping.
    The result contains no source keys. Distinct base rows claiming the same later
    subscription remain unresolved together. An independently established
    expected_snapshot must match the first eligible date supplied.
    """
    month_maturity_day(month)
    if not isinstance(cohort, (list, tuple)) or not cohort:
        raise ValueError("expected a nonempty cohort list or tuple")
    identities = set()
    for base in cohort:
        key = _identity(base)
        if key in identities:
            raise ValueError("duplicate identity in the base cohort")
        identities.add(key)
        if _day(base.get("expiry")).isoformat()[:7] != month:
            raise ValueError("mixed or incorrect expiry month")

    day = first_complete_list(month, snapshots)
    if expected_snapshot is not None:
        _day(expected_snapshot)
        if day != expected_snapshot:
            raise ValueError("the first eligible snapshot differs from the expected date")
    if day is None:
        return None
    later = snapshots[day]
    if not isinstance(later, (list, tuple)) or not later:
        raise ValueError("the selected snapshot must be a nonempty list or tuple")
    by_org = defaultdict(list)
    for row in later:
        _validate(row)
        _status(row)
        if not row.get("org"):
            raise ValueError("missing organisation in the selected snapshot")
        by_org[row["org"]].append(row)

    matches = [find(base, by_org[base["org"]])[0] for base in cohort]
    claims = Counter(id(row) for row in matches if row is not None)
    details = []
    groups = defaultdict(list)
    for base, row in zip(cohort, matches):
        if row is not None and claims[id(row)] > 1:
            reason = "multiple subscriptions claim the same later row"
            held = "pending: pairing (" + reason + ")"
            result = dict(outcome=held, observed=held, flags=[], mature=True, found_by=reason, evidence=[])
        else:
            result = classify(base, by_org[base["org"]], day)
        details.append(result)
        groups[base["org"]].append(result["outcome"])
    return {
        "month": month,
        "snapshot": day,
        "subscriptions": dict(Counter(item["outcome"].split(":")[0] for item in details)),
        "organisations": dict(Counter(organisation(values) for values in groups.values())),
        "details": details,
    }
