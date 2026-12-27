"""Use a hand-enumerated sequence before checking larger comparisons."""

import pytest

pytest.importorskip("numpy")

from fsr.retention.bootstrap import _counts, _summarise, _trials, intervals
from fsr.retention.exposure import Cause, Segment
from fsr.retention.risk import _prepare


def test_sample_whole_firms_and_preserve_repeats():
    sample = tuple(_counts(["a", "b", "c"], 4, 81))
    assert sample == ({"a": 2, "b": 1}, {"a": 1, "b": 1, "c": 1},
                      {"a": 1, "b": 2}, {"b": 3})
    parts = (Segment("one", "a", 0, 1, Cause.RETURN),
             Segment("two", "a", 0, 1, Cause.CENSOR),
             Segment("three", "b", 0, 1, Cause.CENSOR),
             Segment("four", "c", 0, 1, Cause.RETURN))
    got = list(_trials(_prepare(parts, [1]), sample, [1]))
    assert got == [{1: 3 / 5}, {1: 1 / 2}, {1: 3 / 4}, {1: 1.0}]
    assert intervals({"x": parts}, [1], seed=81)["x"][1].valid == 0


def test_all_segments_together_and_invalid_draws():
    rows = (Segment("one", "a", 0, 1, Cause.GAP), Segment("one", "a", 2, 4, Cause.RETURN),
            Segment("two", "b", 0, 2, Cause.CENSOR), Segment("three", "c", 2, 4, Cause.CENSOR))
    schedule = _prepare(rows, [4])
    weights = ({"a": 2, "b": 1}, {"b": 3}, {"a": 3}, {"c": 3})
    data = [x[4] for x in _trials(schedule, weights, [4])]
    assert data == [0.0, "unsupported tail", "interrupted support", "no initial support"]
    result = _summarise(data)
    assert (result.valid, result.lower, result.upper) == (1, None, None)
    assert dict(result.failures) == {k: 1 for k in data[1:]}


def test_order_statistics():
    for n, lo, hi in [(21, 0, 20), (61, 2, 58), (2000, 50, 1949)]:
        result = _summarise(list(reversed(range(n))))
        assert (result.lower, result.upper, result.valid) == (lo, hi, n)


def test_missing_key_is_horizon_specific_and_pairing_is_stable():
    parts = tuple(Segment(str(i), str(i), 0, 4, Cause.CENSOR) for i in range(5))
    late = Segment("late", None, 2, 4, Cause.RETURN)
    paths = {"a": parts, "b": [late, *parts], "c": reversed(parts)}
    result = intervals(paths, [2, 4], repeats=20, seed=81)
    assert result["a"] == result["c"]
    assert result["a"][2] == result["b"][2]
    assert result["a"][4].lower == 1 and result["a"][4].valid == 20
    assert result["b"][4].reason == "unknown organisation"
    assert result["b"][4].valid == 0
    assert intervals({"a": []}, [1], seed=81)["a"][1].reason == "no initial support"


def test_some_samples_lose_support():
    parts = [Segment(str(i), str(i), 0, 3 if i < 5 else 1, Cause.CENSOR) for i in range(10)]
    out = intervals({"main": parts}, [1, 3], repeats=2000, seed=81)["main"]
    assert out[1].valid == 2000
    assert 0 < out[3].valid < 2000 and out[3].upper is None
    assert dict(out[3].failures) == {"unsupported tail": 2000 - out[3].valid}


@pytest.mark.parametrize("seed,repeats", [(True, 4), (-1, 4), (0, 1), (0, False)])
def test_bad_parameters(seed, repeats):
    with pytest.raises(ValueError):
        intervals({"x": []}, [1], seed=seed, repeats=repeats)


def test_pairing_uses_firms_exclusive_to_either_scenario():
    from dataclasses import FrozenInstanceError

    def cohort(keys, exit_key):
        return [Segment(k, k, 0, 2, Cause.RETURN if k == exit_key else Cause.CENSOR)
                for k in keys]

    # The sorted union gives PCG64 draws fdd bba and aab edf at seed zero.
    # In the first scenario remove f from each draw, in the second remove a.
    series = {"west": cohort("edcba", "b"), "east": cohort("fedcb", "f")}
    pairs = intervals(series, [2], seed=0, repeats=2)
    west, east = pairs["west"][2], pairs["east"][2]
    assert (west.lower, west.upper, west.valid) == (3 / 5, 4 / 5, 2)
    assert (east.lower, east.upper, east.valid) == (3 / 4, 4 / 5, 2)
    assert west.failures == east.failures == () and west.reason is east.reason is None
    assert intervals(dict(reversed(series.items())), [2], seed=0, repeats=2) == pairs
    with pytest.raises(FrozenInstanceError):
        west.lower = 0


def test_first_missing_key_only_blocks_later_requested_days():
    paths = [Segment(k, k, 0, 9, Cause.CENSOR) for k in "abcde"]
    paths.extend([Segment("late", None, 6, 9, Cause.CENSOR),
                  Segment("early", None, 2, 3, Cause.RETURN)])
    result = intervals({"audit": paths}, iter([2, 5, 9]), seed=17, repeats=4)["audit"]
    assert set(result) == {2, 5, 9}
    assert (result[2].valid, result[2].lower, result[2].upper) == (4, 1, 1)
    for day in (5, 9):
        withheld = result[day]
        assert withheld.reason == "unknown organisation"
        assert withheld.lower is withheld.upper is None and withheld.valid == 0


def test_reject_invalid_requests_even_if_no_draw_is_possible():
    with pytest.raises(ValueError, match="comparison family"):
        intervals({}, [2], seed=1)
    for seed, count in [(1, 2.0), (2.0, 2), (False, 2), (-1, 2), (2, 1)]:
        with pytest.raises(ValueError, match="two draws"):
            intervals({"empty": ()}, [2], seed=seed, repeats=count)


def test_original_screen_takes_priority_over_missing_keys():
    only_unknown = (Segment("one", None, 0, 2, Cause.CENSOR),)
    result = intervals({"audit": only_unknown}, [1], seed=1)["audit"][1]
    assert result.reason == "fewer than five organisations"
    assert result.lower is result.upper is None and result.valid == 0


def test_shared_reporting_days_and_failure_details():
    parts = [Segment(k, k, 0, 6, Cause.CENSOR) for k in "abcde"]
    outputs = intervals({"one": iter(parts), "two": iter(parts)}, iter([1, 4]), seed=0, repeats=3)
    assert list(outputs["two"]) == [1, 4]
    assert outputs["one"] == outputs["two"]
    incomplete = _summarise(["unsupported tail", "interrupted support", 0.5, "unsupported tail"])
    assert incomplete.reason == "incomplete support across draws"
    assert incomplete.valid == 1 and incomplete.lower is incomplete.upper is None
    assert incomplete.failures == (("interrupted support", 1), ("unsupported tail", 2))


def test_sampling_rejects_unknown_firms_active_on_day_one():
    from fsr.retention.bootstrap import intervals
    from fsr.retention.exposure import Cause, Segment

    group = [Segment(k, k, 0, 3, Cause.CENSOR) for k in "abcde"]
    group.append(Segment("extra", None, 0, 1, Cause.RETURN))
    outputs = intervals({"sample": group}, [1, 3], seed=0, repeats=2)["sample"]
    for item in outputs.values():
        assert item.reason == "unknown organisation" and item.valid == 0
        assert item.lower is item.upper is None


def test_draw_counts_are_native_integers():
    from enum import IntEnum
    from fsr.retention.bootstrap import _counts, intervals

    class Code(IntEnum):
        PAIR = 2

    with pytest.raises(ValueError, match="two draws"):
        intervals({"empty": ()}, [1], repeats=Code.PAIR, seed=1)
    draw = next(_counts(["a", "b"], 1, 0))
    assert sum(draw.values()) == 2 and all(type(n) is int for n in draw.values())


def test_no_sampling_when_all_requested_days_are_withheld(monkeypatch):
    from fsr.retention import bootstrap
    from fsr.retention.exposure import Cause, Segment

    def unexpected_draw(*args):
        pytest.fail("a withheld series must not be resampled")

    monkeypatch.setattr(bootstrap, "_counts", unexpected_draw)
    single = Segment("one", "red", 0, 2, Cause.RETURN)
    result = bootstrap.intervals({"small": [single]}, [1], repeats=2, seed=4)
    assert result["small"][1].reason == "fewer than five organisations"
