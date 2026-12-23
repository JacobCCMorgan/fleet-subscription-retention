"""Synthetic boundary cases. Each assertion concerns the entire record."""
from itertools import permutations

import pytest

from fsr.boundary import boundary
from fsr.history import replay

A = [("x", "a", "b")]
B = [("x", "b", "a")]
P = "2031-01-04"
N = "2031-01-06"
X = {"x": "a"}


@pytest.mark.parametrize("state,cut", [("b", 1), ("a", 0)])
def test_single_edit(state, cut):
    got = boundary({"x": state}, [A])
    assert got["solutions"] == [((0,), cut)]
    assert got["ends"] == [{"x": "b"}]


def test_atomic_changes_and_inconsistent_evidence():
    two = [*A, ("y", "c", "d")]
    assert boundary(dict(X, y="d"), [two])["code"] == "partial"
    assert boundary({"x": "z"}, [A])["code"] == "no order"
    assert boundary(X, [two])["code"] == "missing evidence"
    assert boundary(X, [A], unique=False)["code"] == "missing evidence"
    assert boundary(X, [A + A])["code"] == "repeated field"
    assert boundary(X, [A] * 9)["code"] == "search limit"
    assert boundary(X, [A], prior={"x": "z"})["code"] == "no order"
    assert boundary({"x": "b", "y": "c"}, [two, B + [("y", "d", "c")]])["code"] == "no order"


def test_independent_edits_bracket_the_cut():
    changed = [("y", "c", "d")]
    for events in permutations([A, changed]):
        result = boundary({"x": "b", "y": "c"}, iter(events))
        assert result["orders"] == len(result["solutions"]) == 1
        assert result["ends"] == [{"x": "b", "y": "d"}]


def test_begin_tomorrow_from_the_resolved_state():
    start, = boundary(X, [A])["ends"]
    assert replay(start, [(N, B)])["state"] == X


def test_joint_previous_day():
    assert boundary(X, [], earlier=[(P, A)])["code"] == "earlier contradiction"
    assert boundary(X, [], earlier=iter([(P, A), (P, B)]))["code"] == "no change"
    assert boundary({}, [], earlier=[(P, A)])["code"] == "missing evidence"
    assert boundary({"x": "b"}, [A], earlier=[(P, B)])["code"] == "adopt"


def test_ambiguous_end_cannot_be_resolved_by_the_scoring_target():
    got = boundary(X, [A, B])
    assert got["code"] == "several ends"
    assert (got["orders"], len(got["solutions"]), len(got["ends"])) == (2, 3, 2)
    with pytest.raises(TypeError):
        boundary(X, [A, B], endpoint={"x": "b"})
    known = boundary(X, [A, B], prior=X)
    assert known["ends"] == [X] and len(known["solutions"]) == 2
    assert boundary(X, [A, B], times=[2, 1])["ends"] == [{"x": "b"}]
    with pytest.raises(ValueError):
        boundary(X, [A], times=[])


def test_noop_does_not_supply_evidence():
    line = [("x", "a", "a")]
    assert boundary(X, [line])["noop"] == 1
    assert boundary({"x": "b"}, [A, line])["code"] == "adopt"
    assert boundary({"x": "z"}, [line, A])["code"] == "no order"


def test_cycle_and_cut_are_different_counts():
    ring = [A, [("x", "b", "c")], [("x", "c", "a")]]
    for order in permutations(ring):
        r = boundary({"x": "b"}, order)
        assert (r["orders"], len(r["solutions"]), len(r["ends"])) == (3, 4, 3)
        assert boundary({"x": "b"}, order, prior=X)["ends"] == [X]
    r = boundary({"x": "b"}, ring[:2])
    assert r["starts"] == [X] and r["ends"] == [{"x": "c"}]
    both = boundary(dict(X, y="d"), [A + [("y", "c", "d")], B])
    assert both["solutions"] == [((0, 1), 2)]


def test_diagnostic_time_does_not_select_an_order():
    before = [("x", "a", "a")]
    after = [("x", "b", "b")]
    r = boundary(X, [before, A, after], times=[3, 2, 3])
    assert r["noop_checks"] == {0: "conflict", 2: "compatible"}
    assert r["ends"] == [{"x": "b"}]
    assert boundary(X, [A, B, after])["code"] == "several ends"
    assert boundary(X, [A, B, after])["noop_checks"] == {2: "compatible"}
    assert boundary({}, [after])["noop_checks"] == {0: "unknown"}


@pytest.mark.parametrize("other", ["a", "b"])
def test_duplicate_field_in_an_unchanged_record_has_no_decision_power(other):
    note = [("x", "a", "a"), ("x", other, other)]
    rows = [A, note]
    cut = boundary({"x": "a"}, rows)
    trace = replay({"x": "a"}, [(P, row) for row in rows])
    assert cut["noop_checks"] == trace["noop_checks"] == {1: "unknown"}
    assert cut["code"] == "adopt" and cut["ends"] == [trace["state"]] == [{"x": "b"}]
    mixed = A + note
    assert boundary({"x": "a"}, [mixed])["code"] == "repeated field"
    assert replay({"x": "a"}, [(P, mixed)])["code"] == "repeated field"
