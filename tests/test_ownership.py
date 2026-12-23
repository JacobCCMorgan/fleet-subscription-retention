from itertools import permutations

import pytest

from fsr.ownership import candidates, guarded_changes
from fsr.history import replay


def test_same_day_rename_then_identifier_correction():
    start = {"org": "A", "unit": "U", "vin": "V"}
    rename = (["A"], "U", [("unit", "U", "W")], None)
    fix = (["A"], "W", [("vin", "V", "X")], None)
    other = dict(start, org="B")
    for order in permutations([rename, fix]):
        assert candidates({0: start, 1: other}, iter(order)) == [{0}, {0}]
        days = [("2031-02-05", guarded_changes(unit, changes)) for _, unit, changes, _ in order]
        assert replay(start, days)["state"] == {"org": "A", "unit": "W", "vin": "X"}
        assert candidates({0: start, 1: dict(start, unit="W", vin="Z")}, order) == [{0, 1}, {0, 1}]


def test_competing_organisations_do_not_merge():
    rows = {0: {"org": "A", "unit": "U"}, 1: {"org": "B", "unit": "U"}}
    records = [(orgs, "U", [], None) for orgs in (["A", "B"], ["A"], [], ["B"])]
    assert candidates(rows, records) == [{0, 1}, {0}, set(), {1}]
    assert candidates(rows, [(["A"], "", [], None)]) == [set()]
    with pytest.raises(ValueError):
        candidates({0: {}}, records)
    with pytest.raises(ValueError):
        guarded_changes("W", [("unit", "Z", "U")])


def test_present_unit_is_required_even_if_the_value_chain_connects():
    state = {"org": "A", "unit": "W", "serial": "S"}
    rows = [(["A"], None, [], "S")]
    assert candidates({1: state}, rows) == [{1}]
    changes = guarded_changes("U", [("serial", "S", "T")])
    assert not replay(state, [("2031-02-05", changes)])["reached"]


def test_closures_follow_device_changes_in_either_file_order():
    snap = {1: dict(org="A", unit="U", serial="S"), 2: dict(org="B", unit="U", serial="T")}
    swap = (["A"], "U", [("serial", "S", "T")], None)
    close = (["A"], None, [], " t ")
    for order in permutations([swap, close]):
        stream = ((iter(orgs), unit, iter(changes), device) for orgs, unit, changes, device in order)
        assert candidates(snap, stream) == [{1}, {1}]
    assert candidates(snap, [close]) == [set()]


def test_device_reuse_broadens_closures_without_merging_unit_edits():
    snap = {1: dict(org="A", unit="U", serial="S"), 2: dict(org="A", unit="V", serial="T")}
    records = [(["A"], "W", [("serial", "S", "T")], None),
               (["A"], "U", [("unit", "U", "W")], None),
               (["A"], "V", [("serial", "T", None)], None),
               (["A"], None, [], "T")]
    assert candidates(snap, records) == [{1}, {1}, {2}, {1, 2}]
    assert candidates(snap, records + [(["A"], None, [], "")])[-1] == set()
