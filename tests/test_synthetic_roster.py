"""Synthetic point-in-time evidence, identification and calendar boundaries."""
from dataclasses import FrozenInstanceError
from datetime import date, datetime, timedelta

import pytest

from fsr.renewal.roster import Field, Member, build_roster

DAY = date(2032, 6, 28)
MONTH = "2032-07"
LATER = DAY + timedelta(days=1)
EARLIER = DAY - timedelta(days=1)


def record(**overrides):
    row = dict(key="K1", org="FLEET (A)", vin="V1", unit="U1", serial="S1",
               status="active", current_generation=True, expiry="2032-07-01",
               contract="2030-06-28")
    row.update(overrides)
    return row


def single(**overrides):
    return build_roster(DAY, MONTH, [record(**overrides)])


def test_rebuild_without_future_sources_respects_full_keys_and_source_order():
    first = record(contract=Field("2030-06-28", "roster.contract", EARLIER))
    second = record(key="K2", org="FLEET (B)", expiry="2032-07-10", contract="2030-06-29")
    third = record(key="K3", vin="V3", expiry="2032-07-31", contract=None, pilot=True)
    later = dict(snapshot=LATER, key="K1", outcome="ignored")
    roster = build_roster(DAY, MONTH, [third, later, first, second],
                          truncated=[second, first, third])
    assert (roster.day, roster.month) == (DAY, MONTH)
    assert roster.members == (
        Member("K1", "FLEET (A)", date(2032, 7, 1), 3, 2, date(2030, 6, 28), "V1", "U1", "S1"),
        Member("K2", "FLEET (B)", date(2032, 7, 10), 12, 1, date(2030, 6, 29), "V1", "U1", "S1"),
        Member("K3", "FLEET (A)", date(2032, 7, 31), 33, None, None, "V3", "U1", "S1"),
    )
    assert roster.excluded == ()
    assert tuple(key for key, _ in roster.trace) == ("K1", "K2", "K3")
    assert dict(roster.trace[0][1])["contract"] == first["contract"]
    assert dict(roster.trace[2][1])["pilot"] == Field(True, "roster.pilot", DAY)
    first["org"] = "CHANGED"
    match = roster.members[0].row()
    assert match == {k: v for k, v in record().items() if k != "key"}
    match.clear()
    assert roster.members[0].row()["org"] == "FLEET (A)"
    with pytest.raises(FrozenInstanceError):
        roster.members[0].org = "CHANGED"


@pytest.mark.parametrize("name", [*record(), "internal", "test_name", "excluded_series", "pilot"])
def test_no_late_or_misattributed_replacement_even_at_equal_values(name):
    value = record().get(name, False)
    for field in (Field(value, "roster." + name, LATER),
                  Field(value, "roster.another_column", DAY),
                  Field(value, "outcomes." + name, DAY)):
        with pytest.raises(ValueError, match="source or unavailable"):
            single(**{name: field})


@pytest.mark.parametrize("changed", [
    dict(org="FLEET (B)"), dict(key="K2"), dict(contract="2030-06-27"),
    dict(expiry="2032-07-02"), dict(pilot=True), dict(status="inactive"),
    dict(contract=Field("2030-06-28", "roster.contract", EARLIER)),
    dict(contract=Field("2030-06-28", "roster.contract", DAY, valid=False)),
])
def test_rebuild_rejects_drift_even_when_counts_or_derived_years_match(changed):
    with pytest.raises(ValueError, match="cutoff audit"):
        build_roster(DAY, MONTH, [record()], truncated=[record(**changed)])


def test_rebuild_compares_exclusions_and_missing_rows_too():
    rows = [record(), record(key="K2", internal=True)]
    for other in ([record()], [record(), record(key="K2", status="inactive")],
                  [record(), record(key="K2", internal=True, contract=None)]):
        with pytest.raises(ValueError, match="cutoff audit"):
            build_roster(DAY, MONTH, rows, truncated=other)
    with pytest.raises(ValueError, match="wrong roster snapshot"):
        build_roster(DAY, MONTH, rows, truncated=[*rows, record(snapshot=LATER)])


@pytest.mark.parametrize("changes,reason", [
    (dict(org=None, internal=True), "missing_org"),
    (dict(org=""), "missing_org"),
    (dict(internal=True, test_name=True), "internal"),
    (dict(test_name=True, excluded_series=True), "test_name"),
    (dict(excluded_series=True, status="inactive"), "excluded_series"),
    (dict(status="suspended", current_generation=False), "not_active"),
    (dict(status=None), "not_active"),
    (dict(current_generation=False, expiry=None), "not_current"),
    (dict(current_generation=None), "not_current"),
    (dict(expiry="2032-08-01"), "other_month"),
    (dict(expiry="2031-07-01"), "other_month"),
    (dict(expiry=None), "invalid_expiry"),
    (dict(expiry="2032-07-32"), "invalid_expiry"),
    (dict(expiry=Field("2032-07-01", "roster.expiry", DAY, False)), "invalid_expiry"),
])
def test_first_exclusion_is_reproducible(changes, reason):
    roster = single(**changes)
    assert roster.excluded == (("K1", reason),)
    assert roster.members == ()


@pytest.mark.parametrize("contract", [None, "", "?", "2032-06-29", "2032-08-30", "2031-02-29",
                                      "20300628", Field("2030-06-28", "roster.contract", DAY, False)])
def test_unusable_contract_keeps_member_but_supplies_no_matching_evidence(contract):
    member, = single(contract=contract).members
    assert member.years is member.contract is member.row()["contract"] is None


def test_absent_contract_and_fallback_keys():
    row = record()
    for key in ("vin", "unit", "contract"):
        del row[key]
    member, = build_roster(DAY, MONTH, [row]).members
    assert member.serial == "S1" and member.vin is member.unit is member.years is None
    assert single(contract=DAY.isoformat()).members[0].years == 0


@pytest.mark.parametrize("day,years", [
    (date(2033, 2, 27), 0), (date(2033, 2, 28), 1), (date(2033, 3, 1), 1),
    (date(2036, 2, 28), 3), (date(2036, 2, 29), 4), (date(2036, 3, 1), 4),
])
def test_leap_day_anniversary(day, years):
    month = f"{day.year}-04"
    row = record(contract="2032-02-29", expiry=month + "-01")
    assert build_roster(day, month, [row]).members[0].years == years


@pytest.mark.parametrize("base,other", [
    ({}, dict(unit="U2", serial="S2")),
    (dict(vin=None), dict(vin=None, serial="S2")),
    (dict(vin=None, unit=None), dict(vin=None, unit=None)),
])
def test_duplicate_preferred_identity_rejected_even_with_distinct_row_keys(base, other):
    with pytest.raises(ValueError, match="duplicate preferred"):
        build_roster(DAY, MONTH, [record(**base), record(key="K2", **other)])


def test_equal_tokens_in_different_id_columns_do_not_collide():
    rows = [record(), record(key="K2", vin=None, unit="V1")]
    assert len(build_roster(DAY, MONTH, rows).members) == 2
    with pytest.raises(ValueError, match="roster key"):
        build_roster(DAY, MONTH, [record(), record(internal=True)])


@pytest.mark.parametrize("changes", [
    dict(snapshot=EARLIER), dict(snapshot=LATER), dict(snapshot=DAY.isoformat()),
    dict(key=""), dict(key=None), dict(key=" K"), dict(org=" FLEET"), dict(org="?"),
    dict(vin=None, unit="", serial=None), dict(unit="--"), dict(status="pending"),
    dict(serial=[]), dict(current_generation=1), dict(internal=0), dict(pilot=None),
    dict(expiry=DAY), dict(contract={}), dict(usage=33),
    dict(contract=Field(None, "roster.contract", None)),
    dict(contract=Field(None, "roster.contract", DAY, 0)),
    dict(vin=Field("V1", "roster.vin", DAY, False)),
])
def test_malformed_metadata_or_unusable_identity(changes):
    with pytest.raises(ValueError):
        single(**changes)


def test_require_snapshot_and_schema_even_if_no_one_qualifies():
    for column in ("key", "org", "status", "current_generation", "expiry"):
        row = record(status="inactive")
        del row[column]
        with pytest.raises(ValueError):
            build_roster(DAY, MONTH, [row])
    for rows in ([], [None], [record(snapshot=LATER)]):
        with pytest.raises(ValueError):
            build_roster(DAY, MONTH, rows)


@pytest.mark.parametrize("day,month", [
    (DAY.isoformat(), MONTH), (datetime(2032, 6, 28), MONTH), (DAY, "2032-1"),
    (DAY, "2032-13"), (date(2032, 7, 1), MONTH), (date(2032, 7, 2), MONTH),
])
def test_snapshot_must_precede_a_valid_expiry_month(day, month):
    with pytest.raises(ValueError):
        build_roster(day, month, [record()])


@pytest.mark.parametrize("raw", [" Active ", "ACTIVE", " active ", "aCtIvE"])
def test_status_format_preserves_membership_and_raw_evidence(raw):
    candidate = record(status=raw)
    result = build_roster(DAY, MONTH, [candidate], truncated=[dict(candidate)])
    assert result.members == single().members
    assert not result.excluded
    assert dict(dict(result.trace)["K1"])["status"].value == raw
    assert single(status=" Inactive ").excluded == (("K1", "not_active"),)
