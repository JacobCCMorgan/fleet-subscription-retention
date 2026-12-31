"""Build a renewal roster from information available on its business day."""
from dataclasses import dataclass
from datetime import date

from ..cohort import _identity
from ..rules import _day, _status, _validate
from ..scoring import month_maturity_day

_FLAGS = {"internal", "test_name", "excluded_series", "pilot"}
_DATES = {"contract", "expiry"}
_REQUIRED = {"key", "org", "status", "current_generation", "expiry"}
_COLUMNS = _REQUIRED | _DATES | _FLAGS | {"vin", "unit", "serial"}


@dataclass(frozen=True)
class Field:
    """An observed value with its originating column, availability day and upstream validity."""

    value: str | bool | None
    source: str
    available: date
    valid: bool = True


@dataclass(frozen=True)
class Member:
    key: str
    org: str
    expiry: date
    days: int
    years: int | None
    contract: date | None
    vin: str | None
    unit: str | None
    serial: str | None

    def row(self):
        """A fresh matching row, without provenance, derived features or the internal key."""
        return dict(org=self.org, vin=self.vin, unit=self.unit, serial=self.serial,
                    expiry=self.expiry.isoformat(), status="active", current_generation=True,
                    contract=self.contract.isoformat() if self.contract else None)


@dataclass(frozen=True)
class Roster:
    day: date
    month: str
    members: tuple[Member, ...]
    excluded: tuple[tuple[str, str], ...]
    trace: tuple[tuple[str, tuple[tuple[str, Field], ...]], ...]


def _fields(day, raw):
    if not _REQUIRED <= raw.keys() <= _COLUMNS:
        raise ValueError("missing or unexpected roster column")
    result = {}
    for name, value in raw.items():
        source = f"roster.{name}"
        field = value if isinstance(value, Field) else Field(value, source, day)
        if field.source != source or type(field.available) is not date or field.available > day:
            raise ValueError("incorrect source or unavailable roster field")
        if type(field.valid) is not bool or (not field.valid and name not in _DATES):
            raise ValueError("invalid field flag")
        if name in _FLAGS:
            if type(field.value) is not bool:
                raise ValueError("expected a boolean exclusion or pilot flag")
        elif name != "current_generation" and field.value is not None and type(field.value) is not str:
            raise ValueError("expected text or null")
        result[name] = field
    return result


def _date(field):
    if field is None or not field.valid:
        return None
    try:
        return _day(field.value)
    except ValueError:
        return None


def _exclusion(row, expiry, month):
    for flag in ("internal", "test_name", "excluded_series"):
        if row.get(flag):
            return flag
    if _status(row) != "active":
        return "not_active"
    if not row["current_generation"]:
        return "not_current"
    if expiry is None:
        return "invalid_expiry"
    if expiry.isoformat()[:7] != month:
        return "other_month"
    return None


def _years(start, day):
    if start is None:
        return None
    try:
        anniversary = start.replace(year=day.year)
    except ValueError:  # February 29 in a non-leap year
        anniversary = date(day.year, 2, 28)
    return day.year - start.year - int(day < anniversary)


def _build(day, month, rows, *, complete):
    members, excluded, trace = {}, {}, {}
    identities = set()
    for source in rows:
        if not isinstance(source, dict):
            raise ValueError("expected a roster record")
        raw = source.copy()
        snapshot = raw.pop("snapshot", day)
        if type(snapshot) is not date:
            raise ValueError("expected a snapshot day")
        if complete and snapshot > day:
            continue
        if snapshot != day:
            raise ValueError("wrong roster snapshot")

        fields = _fields(day, raw)
        row = {name: field.value for name, field in fields.items()}
        key = row.pop("key")
        if not key or key.strip() != key or key in trace:
            raise ValueError("expected a unique, nonempty roster key")
        trace[key] = tuple(sorted(fields.items()))
        expiry = _date(fields["expiry"])
        contract = _date(fields.get("contract"))
        if contract and contract > day:
            contract = None
        _validate({name: value for name, value in row.items() if name not in _FLAGS | _DATES})
        reason = _exclusion(row, expiry, month) if row["org"] else "missing_org"
        if reason:
            excluded[key] = reason
            continue

        member = Member(key, row["org"], expiry, (expiry - day).days, _years(contract, day),
                        contract, row.get("vin"), row.get("unit"), row.get("serial"))
        identity = _identity(member.row())
        if identity in identities:
            raise ValueError("duplicate preferred identity in the roster")
        identities.add(identity)
        members[key] = member
    if not trace:
        raise ValueError("missing roster snapshot")
    return Roster(day, month, tuple(members[k] for k in sorted(members)),
                  tuple(sorted(excluded.items())), tuple(sorted(trace.items())))


def build_roster(day: date, month: str, rows, *, truncated=None) -> Roster:
    """Select a pre-month roster and optionally audit a separately truncated source.

    A snapshot defaults to day. Only the full stream can contain later snapshots.
    Plain fields assert availability in the same roster column on day. Use Field
    to supply explicit provenance. Inputs must use the same normalised identity
    keys as later matching rows. Source order is immaterial.
    """
    month_maturity_day(month)
    if type(day) is not date or day >= _day(month + "-01"):
        raise ValueError("the roster day must precede the expiry month")
    roster = _build(day, month, rows, complete=True)
    if truncated is not None and _build(day, month, truncated, complete=False) != roster:
        raise ValueError("cutoff audit failed")
    return roster
