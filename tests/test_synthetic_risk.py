"""Hand-checked product limits for synthetic histories."""
from dataclasses import replace

import pytest

from fsr.retention.exposure import Cause, Segment
from fsr.retention.risk import risk_table


def copies(*rows):
    return tuple(Segment(f"{i}-{k}", str(i), enter, leave, cause)
                 for i in range(5) for k, (enter, leave, cause) in enumerate(rows))


def test_ties_and_late_entry():
    paths = copies((0, 2, Cause.RETURN), (0, 2, Cause.CENSOR),
                   (0, 4, Cause.PROXY), (2, 4, Cause.RETIRED))
    origin, before, tied, after, final, tail = risk_table(reversed(paths), [1, 3, 4, 5])
    assert origin.day == 0 and origin.enter_after == 15 and origin.survival is None
    assert before.survival == 1
    assert (tied.at_risk, tied.returns, tied.censored, tied.enter_after) == (15, 5, 5, 5)
    assert tied.survival == after.survival == 2 / 3
    assert (final.at_risk, final.organisations, final.proxies, final.retired) == (10, 5, 5, 5)
    assert final.survival == 1 / 3 and final.events == 5
    assert tail.survival is None and tail.reason == "unsupported tail"


def test_gap_cannot_be_hidden_by_sparse_query():
    first = copies((0, 2, Cause.GAP))
    last = tuple(replace(s, enter=4, leave=7, cause=Cause.RETURN) for s in first)
    for days in ([7], [3, 5, 7]):
        rows = risk_table(first + last, days)
        assert rows[1].interrupted == 5
        assert rows[-1].reason == "interrupted support" and rows[-1].survival is None
    bridge = tuple(replace(s, key="bridge" + s.key) for s in copies((2, 4, Cause.CENSOR)))
    assert risk_table(first + bridge + last, [7])[-1].survival == 0


def test_no_origin_or_no_rows():
    for paths in ((), copies((1, 2, Cause.RETURN))):
        row = risk_table(paths, [2])[-1]
        assert row.reason == "no initial support" and row.survival is None


def test_pure_censor_and_firm_threshold():
    paths = copies((0, 4, Cause.CENSOR))
    assert risk_table(paths, [4])[-1].survival == 1
    unknown = replace(paths[0], org=None)
    duplicate = replace(paths[1], key="extra")
    row = risk_table((unknown, duplicate) + paths[1:], [4])[-1]
    assert (row.at_risk, row.organisations) == (6, 4)
    assert row.reason == "fewer than five organisations" and row.survival is None


@pytest.mark.parametrize("days", [[], [0], [False], [2.5], [-1], [1, True], [2, 2.0]])
def test_invalid_horizons(days):
    with pytest.raises(ValueError):
        risk_table((), days)


def test_invalid_paths():
    first = Segment("s", "a", 0, 3, Cause.GAP)
    later = Segment("s", "a", 4, 5, Cause.CENSOR)
    for paths in ((first,), (first, replace(later, enter=2)), (first, replace(later, enter=3)),
                  (first, replace(later, org="other")), (replace(first, cause=Cause.RETURN), later)):
        with pytest.raises(ValueError):
            risk_table(paths, [5])
