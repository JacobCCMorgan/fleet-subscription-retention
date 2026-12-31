"""Synthetic checks for the assumptions behind the joint display."""

from dataclasses import FrozenInstanceError
from datetime import date
from enum import IntEnum

import pytest

from fsr.renewal.disclosure import bands, protect
from fsr.renewal.roster import Member


def test_each_sparse_merge_reduces_the_number_of_bands(monkeypatch):
    from fsr.renewal import disclosure

    # A two-bin split has at most one merge, irrespective of the smaller side.
    # Bound the search directly to catch stalled merges without a wall-clock test.
    def checked_next(indices, default):
        nonlocal steps
        result = next(indices, default)
        if result is not None:
            steps += 1
            assert steps <= 1
        return result

    monkeypatch.setattr(disclosure, "next", checked_next, raising=False)
    rows = [Member(str(i), str(i), date(2035, 7, 8), 10, None, None, None, "u", None)
            for i in range(5)]
    for group in ([], rows):
        steps = 0
        result, = bands(group, "size")
        assert result.label == "overall"


def test_result_fields_cannot_be_reassigned():
    group, = bands([], "days")
    display = protect({"a": 2}, {}, {})
    with pytest.raises(FrozenInstanceError):
        group.label = "other"
    with pytest.raises(FrozenInstanceError):
        display.counts = {"a": 2}


def test_counts_are_checked_even_after_a_valid_first_cell():
    with pytest.raises(ValueError):
        protect({"valid": 6, "invalid": -1}, {}, {})


def test_a_small_cell_in_either_position_withdraws_the_same_joint_query():
    for a, b in ((8, 4), (4, 8)):
        display = protect({"a": a, "b": b}, {"both": ("a", "b")}, {"share": ("a", "both")})
        assert display.counts["both"] == "withheld"
        assert display.rates["share"] is None


def test_reject_malformed_rate_definitions_with_a_schema_diagnostic():
    for query in (("a",), ("a", "b", "c")):
        with pytest.raises(ValueError, match="numerator and denominator"):
            protect({"a": 5, "b": 8, "c": 7}, {}, {"ratio": query})


def test_ordinal_codes_and_boolean_flags_do_not_supply_elapsed_time():
    class Stage(IntEnum):
        READY = 10

    def member(days, years):
        return Member("a", "Fleet A", date(2035, 7, 8), days, years, None, None, "u", None)

    with pytest.raises(ValueError):
        bands([member(Stage.READY, 1)], "days")
    with pytest.raises(ValueError):
        bands([member(10, False)], "tenure")
