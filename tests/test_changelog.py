"""Change-log parsing, pairing to a snapshot, and the three counting units."""
import pytest

from conftest import make_row
from dialect import DIALECT, log_row
from fsr.changelog import candidate_pairs, clean_org, count_units, exchange_groups, pair_log_line, parse, transfer_groups, union, whole_rows


def test_an_update_line_gives_the_unit_and_each_changed_field():
    event = parse("EDIT UNIT u1 | end_day=2031-08-20>2032-08-20; state=active>deleted; back_day=null>2031-08-25; note=a>b", DIALECT)
    assert (event.kind, event.unit) == ("update", "U1")
    assert event.changes == (("expiry", "2031-08-20", "2032-08-20"), ("status", "active", "deleted"), ("returned", None, "2031-08-25"))
    assert event.unrecognised == (("note", "a", "b"),)


@pytest.mark.parametrize("line,kind,unit,serial", [
    ("UNIT U7 RETIRED BY SWAP", "exchange out", "U7", ""),
    ("UNIT U8 STARTED BY SWAP", "exchange in", "U8", ""),
    ("MOVE OUT UNIT U3 to ORG B", "transfer out", "U3", ""),
    ("MOVE IN UNIT U3 from ORG A", "transfer in", "U3", ""),
    ("CLOSED OLD DEVICE sn5", "old device closed", "", "SN5"),
    ("something else entirely", "other", "", ""),
])
def test_line_kinds(line, kind, unit, serial):
    event = parse(line, DIALECT)
    assert (event.kind, event.unit, event.serial) == (kind, unit, serial)


def test_a_credential_row_is_never_parsed_even_when_it_looks_like_an_update():
    assert parse("EDIT UNIT U1 | secret=old>new", DIALECT).kind == "not parsed"


LIST_ROWS = [make_row(org="ORG A (123)"), make_row(org="ORG A (123)", unit="U2", vin="VIN2", serial="SN2"), make_row(org="TWIN (1)", unit="U5"),
             make_row(org="TWIN (2)", unit="U5"), make_row(org="ORG C (9)", unit="U7"), make_row(org="ORG C (9)", unit="U7", vin="VIN8", status="deleted")]


@pytest.mark.parametrize("org,unit,how", [
    ("ORG A", "U2", "organisation + unit"),
    ("TWIN", "U5", "the name stands for several organisations on the list"),
    ("ORG C", "U7", "several rows by organisation + unit"),
    ("ORG A", "U9", "unit number not on the list for this organisation"),
    ("ORG Z", "U1", "organisation not on the list"),
])
def test_pairing_a_log_line_to_a_snapshot(org, unit, how):
    row, got = pair_log_line(org, unit, LIST_ROWS)
    assert got == how and (row is not None) == (how == "organisation + unit")


def test_the_list_writes_a_number_after_the_name_and_the_log_does_not():
    assert clean_org("ORG A (123)") == "ORG A" and clean_org("ORG A ()") == "ORG A" and clean_org("ORG (A) B") == "ORG (A) B"


def test_rows_distinct_rows_and_largest_multiplicity_are_three_numbers():
    edit = log_row("2031-08-05", "EDIT UNIT U1 | state=active>unpaid")
    other = log_row("2031-08-06", "EDIT UNIT U2 | state=active>deleted")
    older, newer = [edit, edit, other], [edit, other, other, other]
    assert whole_rows(older)[edit] == 2
    assert union([older, newer]) == {edit: 2, other: 3}
    is_update = lambda row: parse(row[2], DIALECT).kind == "update"
    assert count_units([older, newer], is_update) == {"rows per export": [3, 4], "distinct whole rows": 2, "rows keeping the largest multiplicity": 5}


def test_an_exchange_is_two_rows_and_a_group_of_two_plus_two_gives_no_pairing():
    rows = [log_row("2031-08-05", "UNIT U1 RETIRED BY SWAP"), log_row("2031-08-05", "UNIT U9 STARTED BY SWAP"),
            log_row("2031-08-06", "UNIT U2 RETIRED BY SWAP", "ORG B"), log_row("2031-08-06", "UNIT U3 RETIRED BY SWAP", "ORG B"),
            log_row("2031-08-06", "UNIT U4 STARTED BY SWAP", "ORG B"), log_row("2031-08-06", "UNIT U5 STARTED BY SWAP", "ORG B")]
    groups = exchange_groups(rows, DIALECT)
    assert groups[0] == {"day": "2031-08-05", "org": "ORG A", "out": ["U1"], "in": ["U9"]}
    assert candidate_pairs(groups) == {"groups": 2, "rows": 6, "candidate pairs": 3, "sizes": {"1+1": 1, "2+2": 1}}


def test_a_transfer_is_written_once_on_each_side():
    rows = [log_row("2031-08-05", "MOVE OUT UNIT U3 to ORG B", "ORG A"), log_row("2031-08-05", "MOVE IN UNIT U3 from ORG A", "ORG B")]
    assert transfer_groups(rows, DIALECT) == [{"day": "2031-08-05", "unit": "U3", "out": ["ORG A"], "in": ["ORG B"]}]


def test_a_label_the_dialect_does_not_name_is_kept_apart_with_its_values():
    # a wording that writes the truck id under a label of its own must not be read past as if nothing identifying changed
    event = parse("EDIT UNIT U1 | Truck Ref=V1>V9", DIALECT)
    assert event.changes == () and event.unrecognised == (("Truck Ref", "V1", "V9"),)


def test_labels_are_matched_exactly_and_never_by_resemblance():
    event = parse("EDIT UNIT U1 | VIN=V1>V9; vin=V1>V9", DIALECT)
    assert event.changes == (("vin", "V1", "V9"),) and event.unrecognised == (("VIN", "V1", "V9"),)


def test_renamed_identity_labels_and_ignored_labels():
    event = parse("EDIT UNIT U1 | truck_id=V1>V9; number=U1>U2; start_day=2031-01-01>2031-01-02", DIALECT)
    assert event.changes == (("vin", "V1", "V9"), ("unit", "U1", "U2")) and event.unrecognised == ()


def test_all_changes_of_one_line_stay_together_in_the_order_written():
    event = parse("EDIT UNIT U1 | state=active>deleted; end_day=2031-08-20>2031-08-21", DIALECT)
    assert [c[0] for c in event.changes] == ["status", "expiry"]
