"""Synthetic, normalised change records."""
from itertools import permutations

import pytest

from fsr.history import SnapshotEvidence, business_day, export_check, identity_tokens, replay, unknown_effect

D = "2031-02-04"
N = "2031-02-05"


def work(*rows):
    return replay({"x": 0, "y": 2}, ((D, row) for row in rows))


def test_same_day_atomicity():
    for rows in permutations([[("x", 0, 1), ("y", 3, 2)], [("x", 1, 2), ("y", 2, 3)]]):
        assert work(*rows)["code"] == "no order"
    for rows in permutations([[("x", 0, 1), ("y", 2, 3)], [("x", 1, 2), ("y", 3, 2)]]):
        assert work(*rows)["state"] == {"x": 2, "y": 2}


def test_repeats_forks_and_limits():
    row = [("x", 0, 1)]
    assert work(row, row)["code"] == "no order"
    assert work(row, [("x", 0, 2)])["code"] == "no order"
    assert work(row + row)["code"] == "repeated field"
    assert work(*([row] * 11))["code"] == "search limit"
    assert work([("z", 1, 2)])["code"] == "missing field"
    assert work([("x", 0, 0)])["moved"] == set()
    assert work(row, [("x", 1, 0)])["state"]["x"] == 0
    assert work(row, [("y", 2, 4)])["moved"] == {"x", "y"}


def test_calendar_order():
    first = (D, [("x", 0, 1)])
    second = (N, [("x", 1, 2)])
    assert replay({"x": 0}, iter([second, first]))["state"]["x"] == 2
    assert not replay({"x": 0}, [second])["reached"]


@pytest.mark.parametrize("text", [D, D+"T01:00", "", None, "invalid"])
def test_export_is_aware(text):
    with pytest.raises(ValueError):
        business_day(text)


def test_separate_business_days_and_export_evidence():
    assert business_day(N+"T07:40Z") == D
    assert business_day("2031-08-05T07:40+00:00") == "2031-08-05"
    assert export_check([N], exported_at=N+"T06:00Z") == "contradiction"
    assert export_check([N], day_limit=N) == "time unknown"
    assert export_check([N], exported_at=N+"T20:00Z") == "verified"
    assert SnapshotEvidence(D).confirmed_through is None
    with pytest.raises(ValueError):
        SnapshotEvidence(D, N, N+"T06:00Z")


def test_identity_and_unnamed_changes():
    assert identity_tokens(" a ", [("unit", "a", "b")]) == {("unit", "A"), ("unit", "B")}
    assert identity_tokens("b", [("vin", "v1", "v2")]) & identity_tokens("a", [("unit", "a", "b")])
    assert not unknown_effect([("note", "a", "a")])
    assert unknown_effect([("note", "a", "b")])
    assert unknown_effect([(None, None, "")])


@pytest.mark.parametrize("old,new,review", [
    ("a", "A", True),
    ("left ", "left", True),
    ("", "unknown", True),
    ("", "", False),
])
def test_unknown_values_are_not_unit_numbers(old, new, review):
    assert unknown_effect(iter([("tag", old, new)])) is review


@pytest.mark.parametrize("when", [None, "2031-02-09T12:00:00-08:00"])
def test_coverage_cannot_postdate_the_snapshot(when):
    with pytest.raises(ValueError, match="business day"):
        SnapshotEvidence(D, N, when)
    assert SnapshotEvidence(D, D, when).confirmed_through == D


def test_noop_diagnostics_can_see_intermediate_values_without_changing_the_result():
    result = work([("x", 1, 1)], [("x", 1, 2)], [("x", 0, 1)], [("x", 3, 3)], [("z", 0, 0)])
    assert result["state"]["x"] == 2
    assert result["noop_checks"] == {0: "compatible", 3: "conflict", 4: "unknown"}
    assert work([("x", 1, 1)])["noop_checks"] == {0: "conflict"}


@pytest.mark.parametrize("day,previous,before,midnight", [
    ("2031-02-05", "2031-02-04", "2031-02-05T07:59:59Z", "2031-02-05T08:00Z"),
    ("2031-08-05", "2031-08-04", "2031-08-05T06:59:59Z", "2031-08-05T07:00Z"),
    ("2031-02-05", "2031-02-04", "2031-02-05T16:59+09:00", "2031-02-05T17:00+09:00"),
])
@pytest.mark.parametrize("known", [False, True])
def test_availability_cannot_precede_the_local_snapshot_day(day, previous, before, midnight, known):
    cutoff = previous if known else None
    with pytest.raises(ValueError, match="availability"):
        SnapshotEvidence(day, cutoff, before)
    assert SnapshotEvidence(day, cutoff, midnight).confirmed_through == cutoff
    assert SnapshotEvidence(day, cutoff).available_at is None


def test_historical_label_cannot_postdate_availability_even_without_coverage():
    with pytest.raises(ValueError, match="availability"):
        SnapshotEvidence("2031-02-05", None, "2031-02-04T20:00Z")
    assert SnapshotEvidence(D, D, N + "T08:00Z").business_day == D
