"""Synthetic counts, not operational rates."""
import pytest

from fsr.evaluation import Case, evaluate


def score(base, fixed, wrong, lost, held, missed, independent=True, covered=True, checked=True):
    rows = ([Case(True, True, False)] * (base-lost-held)
            + [Case(True, False, True)] * lost
            + [Case(True, None, False)] * held
            + [Case(False, True, True)] * fixed
            + [Case(False, False, True)] * wrong
            + [Case(False, None, False)] * missed)
    return evaluate(iter(rows), population=100, independent=independent, covered=covered, checked=checked)


@pytest.mark.parametrize("inputs,verdict", [
    ((98, 2, 0, 2, 0, 0), "no improvement"),
    ((92, 2, 6, 0, 0, 0), "improvement below 95%"),
    ((90, 7, 3, 1, 0, 0), "net improvement"),
    ((95, 2, 2, 0, 2, 1), "not assessable"),
    ((95, 1, 4, 3, 0, 0), "no improvement"),
    ((90, 1, 0, 0, 0, 9), "not assessable"),
    ((90, 5, 5, 0, 0, 0, False), "not assessable"),
    ((92, 2, 5, 0, 0, 1), "not assessable"),
    ((93, 2, 5, 0, 0, 0), "net improvement"),
    ((100, 0, 0, 0, 0, 0), "not assessable"),
])
def test_verdict(inputs, verdict):
    assert score(*inputs)["verdict"] == verdict


def test_identified_interval_and_carry_forward_are_distinct():
    got = score(96, 3, 0, 0, 59, 1)
    assert got["correct_bounds"] == (40, 100)
    assert got["net_bounds"] == (-56, 4)
    assert got["fallback_correct_bounds"] == (99, 99)
    assert got["verdict"] == "not assessable"
    assert score(92, 2, 5, 0, 0, 1)["restored"] == 2


@pytest.mark.parametrize("flag", ["independent", "covered", "checked"])
def test_missing_source_evidence(flag):
    assert score(90, 10, 0, 0, 0, 0, **{flag: False})["verdict"] == "not assessable"


def test_bad_counts_and_unknown_baselines():
    evidence = dict(independent=True, covered=True, checked=True)
    with pytest.raises(ValueError):
        evaluate([], population=1, **evidence)
    for args in [(None, True, False), (False, True, False), (True, None, True), (1, 0, False)]:
        with pytest.raises(ValueError):
            Case(*args)
    assert evaluate([], population=0, **evidence)["verdict"] == "not assessable"
    assert evaluate([Case(None, None, False)], population=1, **evidence)["net_bounds"] == (-1, 1)
