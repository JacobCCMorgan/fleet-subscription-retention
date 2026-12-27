"""Hand-counted synthetic risk sets for repeated and omitted firms."""
from fsr.retention.exposure import Cause, Segment
from fsr.retention.risk import _prepare, _sweep


def test_repeated_firm_exits_once_and_unselected_firm_never_enters():
    parts = [
        Segment("a", "omit", 0, 2, Cause.RETURN),
        Segment("b", "twice", 0, 2, Cause.RETURN),
        Segment("c", "once", 0, 4, Cause.CENSOR),
    ]
    schedule = _prepare(parts, [1, 3])
    rows = list(_sweep(schedule, weights={"twice": 2, "once": 1}))
    assert [(r.day, r.at_risk, r.organisations) for r in rows] == [
        (0, 0, 0), (1, 3, 2), (2, 3, 2), (3, 1, 1), (4, 1, 1)]
    assert rows[2].returns == 2
    assert rows[3].survival == 1 / 3


def test_first_gap_reason_survives_the_end_of_the_last_sampled_term():
    parts = [
        Segment("start", "red", 0, 1, Cause.CENSOR),
        Segment("a", "omit", 3, 4, Cause.CENSOR),
        Segment("b", "blue", 3, 4, Cause.CENSOR),
    ]
    rows = _sweep(_prepare(parts, [2, 5]), weights={"red": 1, "blue": 2})
    assert [(row.day, row.reason) for row in rows if row.day >= 2] == [
        (2, "interrupted support"), (3, "interrupted support"),
        (4, "interrupted support"), (5, "interrupted support")]
