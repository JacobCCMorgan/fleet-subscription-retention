"""Synthetic risk sets with tied changes and delayed entries."""
from dataclasses import FrozenInstanceError
from types import SimpleNamespace

import pytest

from fsr.retention.exposure import Cause, Segment
from fsr.retention.risk import Risk, risk_table


def test_origin_is_not_a_disclosure_failure_or_a_numeric_estimate():
    paths = [Segment(key, key, 0, 5, Cause.CENSOR) for key in "abcde"]
    origin, horizon, final = risk_table(iter(paths), iter([5, 2, 2]))
    assert origin == Risk(0, 0, 0, 5, 0, 0, 0, 0, 0, 0, None, "origin")
    assert (horizon.day, horizon.survival, horizon.reason) == (2, 1.0, None)
    assert (final.day, final.at_risk, final.censored) == (5, 5, 5)
    with pytest.raises(FrozenInstanceError):
        final.censored = 0


def test_only_validated_segments_enter_the_sweep():
    path = Segment("one", "north", 0, 2, Cause.RETURN)
    replica = SimpleNamespace(key="two", org="south", enter=0, leave=2, cause=Cause.CENSOR)
    with pytest.raises(TypeError, match="expected segments"):
        risk_table([path, replica], [1])


def test_tied_entries_join_after_the_event_and_before_the_next_day():
    steady = [Segment(key, key, 0, 3, Cause.CENSOR) for key in "abcde"]
    changes = [
        Segment("one", "a", 0, 1, Cause.RETURN),
        Segment("two", "a", 0, 1, Cause.PROXY),
        Segment("three", None, 0, 1, Cause.ASSUMED),
        Segment("four", "f", 0, 1, Cause.RETIRED),
        Segment("five", "g", 1, 3, Cause.RETURN),
    ]
    _, tied, next_day, final = risk_table(reversed(steady + changes), [2])
    assert tied == Risk(1, 9, 6, 1, 1, 1, 1, 1, 0, 0, 6 / 9, None)
    assert tied.events == 3
    assert (next_day.at_risk, next_day.organisations, next_day.survival) == (6, 6, 6 / 9)
    assert final.survival == pytest.approx(5 / 9, rel=0, abs=1e-12)


def test_company_threshold_is_local_but_the_product_uses_all_supported_days():
    paths = [Segment(key, key, 0, 4, Cause.CENSOR) for key in "abcd"]
    paths += [
        Segment("early", "a", 0, 2, Cause.RETURN),
        Segment("late", "e", 2, 4, Cause.CENSOR),
    ]
    _, withheld, visible = risk_table(paths, [4])
    assert (withheld.at_risk, withheld.organisations, withheld.enter_after) == (5, 4, 1)
    assert withheld.reason == "fewer than five organisations" and withheld.survival is None
    assert (visible.at_risk, visible.organisations, visible.survival) == (5, 5, 4 / 5)


def test_unsorted_resumption_after_an_interruption_preserves_the_gap():
    parts = [Segment("later", "east", 3, 4, Cause.CENSOR),
             Segment("later", "east", 0, 1, Cause.GAP)]
    rows = risk_table(parts, [2, 3, 4])
    assert [r.day for r in rows] == [0, 1, 2, 3, 4]
    assert rows[1].interrupted == 1
    assert [r.reason for r in rows[2:]] == ["interrupted support"] * 3
