"""The decision order of `classify`, one synthetic case per rule and per known trap."""
import pytest

from conftest import LIST_DAY, make_row
from fsr.rules import classify, covered_through, find, maturity_day

BASE = make_row()
P_UNIT_ONLY = "pending: pairing (VIN not found; same unit number on a row with another VIN)"
P_NOT_FOUND = "pending: pairing (not found in the organisation)"
P_SEVERAL_VIN = "pending: pairing (several rows by organisation + VIN)"
P_SERIAL_ONLY = "pending: pairing (same organisation and serial, other VIN and unit number)"
P_STILL_ACTIVE = "pending: expired but still active"
#: Sixteen characters of a synthetic VIN. It contains I, O and Q, which a real VIN never does.
SYNTHETIC_VIN = "TEST-VIN-OQI-000"

# (name, base changes, later rows, snapshot day, outcome, observed, flags)
DECISIONS = [
    ("expiry a year later, active, same serial", {}, [make_row(expiry="2032-08-20")], LIST_DAY, "renewed", "renewed", []),
    ("expiry a year later, active, other serial", {}, [make_row(expiry="2032-08-20", serial="SN9")], LIST_DAY, "renewed", "renewed", ["device changed"]),
    ("expiry unchanged, active, other serial: a swap alone is not a renewal", {}, [make_row(serial="SN9")], LIST_DAY, P_STILL_ACTIVE, P_STILL_ACTIVE, ["device changed"]),
    ("expiry moved 46 days, active", {}, [make_row(expiry="2031-10-05")], LIST_DAY, "extended", "extended", []),
    ("deleted, returned before expiry", {}, [make_row(status="deleted", returned="2031-08-10")], LIST_DAY, "not renewed", "not renewed", ["ended early"]),
    ("unpaid", {}, [make_row(status="unpaid")], LIST_DAY, "pending: unpaid", "pending: unpaid", []),
    ("suspended with a short extension: the status comes first", {}, [make_row(status="suspended", expiry="2031-09-10")], LIST_DAY, "pending: suspended", "pending: suspended", []),
    ("the truck is not on the snapshot", {}, [make_row(org="ORG B")], LIST_DAY, P_NOT_FOUND, P_NOT_FOUND, []),
    ("organisation and VIN on two rows", {}, [make_row(expiry="2032-08-20"), make_row(status="deleted", unit="U2")], LIST_DAY, P_SEVERAL_VIN, P_SEVERAL_VIN, []),
    ("expiry unchanged, active, snapshot too early", {}, [make_row()], "2031-09-10", "immature", P_STILL_ACTIVE, []),
    ("expiry a year later but deleted", {}, [make_row(expiry="2032-08-20", status="deleted")], LIST_DAY, "pending: contradiction (extended, not active)", "pending: contradiction (extended, not active)", []),
    ("immature, already looks renewed", {}, [make_row(expiry="2032-08-20")], "2031-09-10", "immature", "renewed", []),
    ("immature, already closed", {}, [make_row(status="deleted", returned="2031-08-25")], "2031-09-10", "immature", "not renewed", []),
    ("only the serial changed, immature", {}, [make_row(serial="SN9")], "2031-09-10", "immature", P_STILL_ACTIVE, ["device changed"]),
    ("moved to another organisation with the same serial and VIN: not followed", {}, [make_row(org="ORG B", expiry="2032-08-20")], LIST_DAY, P_NOT_FOUND, P_NOT_FOUND, []),
    ("no unit number on the base row, found by VIN", {"unit": ""}, [make_row(unit="", expiry="2032-08-20")], LIST_DAY, "renewed", "renewed", []),
    ("old device closed", {}, [make_row(status="inactive", current_generation=False)], LIST_DAY, "not renewed", "not renewed", ["old device closed"]),
    ("inactive, generation not known", {}, [make_row(status="inactive")], LIST_DAY,
     "pending: inactive, device generation not known", "pending: inactive, device generation not known", []),
    ("the snapshot of the maturity day itself does not cover that day", {}, [make_row()], "2031-09-19", "immature", P_STILL_ACTIVE, []),
    ("the snapshot of the day after maturity covers it", {}, [make_row()], "2031-09-20", P_STILL_ACTIVE, P_STILL_ACTIVE, []),
    ("same organisation and serial, other VIN and unit: a reviewer decides", {}, [make_row(vin="VIN2", unit="U2", status="deleted")], LIST_DAY, P_SERIAL_ONLY, P_SERIAL_ONLY, []),
    ("no VIN and no unit number on the base row: the serial is all there is", {"unit": "", "vin": ""}, [make_row(vin="VIN7", unit="U7", expiry="2032-08-20")], LIST_DAY, "renewed", "renewed", []),
]


@pytest.mark.parametrize("name,changes,later,day,outcome,seen,flags", DECISIONS, ids=[c[0] for c in DECISIONS])
def test_decision_order(name, changes, later, day, outcome, seen, flags):
    got = classify(dict(BASE, **changes), later, day)
    assert (got["outcome"], got["observed"], got["flags"]) == (outcome, seen, flags)


# (name, base changes, later rows, outcome, flags, evidence)
DOUBTS = [
    ("VIN and serial both changed, same unit number, expiry a year later: not a renewal on the unit number alone",
     {}, [make_row(vin="VIN2", serial="SN9", expiry="2032-08-20")], P_UNIT_ONLY, [], ["unit number agrees"]),
    ("VIN changed, same unit number and serial, expiry a year later: still a doubt, with what speaks for it",
     {}, [make_row(vin="VIN2", expiry="2032-08-20")], P_UNIT_ONLY, [], ["serial agrees", "unit number agrees"]),
    ("VIN retyped in one character, same unit number and serial",
     {"vin": SYNTHETIC_VIN + "1"}, [make_row(vin=SYNTHETIC_VIN + "2", expiry="2032-08-20")], P_UNIT_ONLY, [],
     ["VIN differs in 1 of 17 characters", "serial agrees", "unit number agrees"]),
    ("no VIN on the base row, unit number on exactly one row",
     {"vin": ""}, [make_row(vin="VIN5", expiry="2032-08-20")], "renewed", [], []),
    ("no VIN on the base row, unit number on two rows",
     {"vin": ""}, [make_row(expiry="2032-08-20"), make_row(status="deleted", serial="SN2")], "pending: pairing (several rows by organisation + unit)", [], []),
    ("no VIN on the base row, only the serial agrees",
     {"vin": ""}, [make_row(unit="U2", expiry="2032-08-20")], "pending: pairing (same organisation and serial, other unit number (the row has no VIN))", [], ["serial agrees"]),
    ("inactive on a current-generation device: held, not a closed old device, not a customer who left",
     {}, [make_row(status="inactive", current_generation=True)], "pending: inactive on a current-generation device", [], []),
    ("the same with a return date: still held, the return date is noted",
     {}, [make_row(status="inactive", current_generation=True, returned="2031-08-25")], "pending: inactive on a current-generation device", ["return date present"], []),
    ("inactive on an old-generation device",
     {}, [make_row(status="inactive", current_generation=False)], "not renewed", ["old device closed"], []),
    ("a row without a status is an ended row and says so",
     {}, [make_row(status="none")], "not renewed", ["status blank"], []),
    ("a year later and active on a current-generation device: the expiry rule comes first",
     {}, [make_row(expiry="2032-08-20", current_generation=True)], "renewed", [], []),
]


@pytest.mark.parametrize("name,changes,later,outcome,flags,evidence", DOUBTS, ids=[c[0] for c in DOUBTS])
def test_doubts_are_held_with_their_evidence(name, changes, later, outcome, flags, evidence):
    got = classify(dict(BASE, **changes), later, LIST_DAY)
    assert (got["outcome"], got["flags"], got["evidence"]) == (outcome, flags, evidence)


def test_an_explicitly_blank_status_is_recorded():
    for status in (None, "", "None", "  "):
        assert classify(BASE, [make_row(status=status)], LIST_DAY)["flags"] == ["status blank"]


def test_rows_of_other_organisations_are_never_candidates():
    row, how, evidence = find(BASE, [make_row(org="ORG B"), make_row(org="ORG C", vin="VIN9")])
    assert (row, how, evidence) == (None, "not found in the organisation", [])


def test_maturity_and_coverage_days():
    assert maturity_day("2031-08-20").isoformat() == "2031-09-19"
    assert covered_through("2031-09-20").isoformat() == "2031-09-19"
