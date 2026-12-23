"""Synthetic examples of evidence that must never be silently accepted or lost."""
from collections import Counter

import pytest

from fsr import continuity as ct


def day(n):
    return f"2031-10-{n:02d}"


def row(n, label="edit"):
    return "operator", day(n), label, "ORG A"


def rows(*numbers):
    return [row(n) for n in numbers]


def assess_pair(exports, **kwargs):
    return ct.assess(exports, day(2), day(4), **kwargs)


PAIR = [rows(1, 2, 3, 4), rows(2, 3, 4, 5)]


@pytest.mark.parametrize("query", [ct.verified_rows, ct.partial_day_excess, ct.coverage, assess_pair])
@pytest.mark.parametrize("dates", [[], [day(5)], [day(5), day(6), day(7)]])
def test_even_empty_or_oversized_date_vectors_are_rejected(query, dates):
    with pytest.raises(ValueError, match="one export day"):
        query(map(iter, PAIR), exported_on=iter(dates))


@pytest.mark.parametrize("limit, dates, verified", [
    (None, None, [2, 3, 4]),
    (100, None, [1, 2, 3, 4]),
    (100, [day(5), day(6)], [1, 2, 3, 4, 5]),
])
def test_one_pass_rows_keep_the_exact_day_set_for_each_boundary_rule(limit, dates, verified):
    expected = Counter(rows(*verified))
    assert ct.verified_rows(PAIR, limit, dates) == expected
    assert ct.verified_rows(map(iter, PAIR), limit, dates) == expected


def test_one_pass_rows_and_dates_preserve_links_and_partial_excess():
    a, b = rows(1, 2, 3, 4, 5), rows(3, 3, 4, 5, 6)
    assert ct.complete_days(iter(a), 5) == [day(2), day(3), day(4)]
    assert ct.link(iter(a), iter(b), 5) == ct.link(a, b, 5)
    dates = [day(6), day(7)]
    assert ct.partial_day_excess(map(iter, [a, b]), 5, iter(dates)) == {day(3): 1}
    assert ct.verified_rows([a, b], 5, dates) == Counter(rows(2, 4, 5, 6))
    assert not assess_pair([a, b], limit=5, exported_on=dates)["ready"]


def test_undated_rows_consume_capacity_without_becoming_evidence():
    data = rows(1, 2, 3) + [("operator", None, "edit", "ORG A"), ("operator", "", "edit", "ORG A")]
    assert ct.verified_rows([data], 5, [day(4)]) == Counter(rows(2, 3))
    assert ct.verified_rows([data], 6, [day(4)]) == Counter(rows(1, 2, 3))


@pytest.mark.parametrize("other", [[], [row(3)], [row(3), row(3), row(3)], [row(3, "different")]])
def test_disputed_days_are_withheld_in_full_even_when_some_rows_agree(other):
    a, b = rows(1, 2, 3, 3, 4, 5), rows(1, 2, 4, 5) + other
    for data in ([a, b], [b, a]):
        assert ct.verified_rows(data) == Counter(rows(2, 4))
        assert not assess_pair(data)["ready"]


def test_identical_complete_copies_preserve_multiplicity_without_double_counting():
    a = rows(1, 2, 3, 3, 4, 5)
    assert ct.verified_rows([a, a[::-1]]) == Counter(rows(2, 3, 3, 4))


def test_a_non_neighbour_dispute_blocks_even_when_both_links_pass():
    a, b, c = rows(1, 2, 3, 4, 5), rows(3, 4, 5, 6), rows(1, 3, 4, 5, 6, 7) + [row(2, "different")]
    data = [a, b, c]
    result = assess_pair(data, limit=100, exported_on=[day(6), day(7), day(8)])
    assert result["coverage"]["every neighbouring pair linked"]
    assert not result["ready"]
    assert result["blocking"][0]["days"] == [day(2)]
    assert ct.verified_rows(data, 100, [day(6), day(7), day(8)]) == Counter(rows(1, 3, 4, 5, 6, 7))


def test_a_reversed_window_is_not_an_empty_success():
    with pytest.raises(ValueError, match="need_from"):
        ct.assess(PAIR, day(4), day(2))
    assert ct.assess(PAIR, day(3), day(3))["ready"]


@pytest.mark.parametrize("dates", [None, [day(5), None]])
def test_a_gap_limit_needs_every_export_date_even_without_the_explicit_flag(dates):
    result = assess_pair(PAIR, exported_on=dates, max_gap_days=1)
    assert not result["ready"]
    assert result["blocking"][0]["reason"] == "an export has no export day on record"


def test_only_the_exact_reviewed_gap_is_accepted_and_it_cannot_waive_a_disagreement():
    def evaluate(pair, accepted=(), limit=1):
        return assess_pair(pair, limit=100, exported_on=[day(5), day(7)], max_gap_days=limit,
                           accepted_gaps=iter(accepted))["ready"]

    gap = (day(5), day(7))
    assert evaluate(PAIR, limit=2)
    assert not evaluate(PAIR)
    assert not evaluate(PAIR, [(day(5), day(8))])
    assert evaluate(PAIR, [gap])
    assert not evaluate([PAIR[0], PAIR[1] + [row(3)]], [gap])


@pytest.mark.parametrize("bad", ["2031-10-03 ", "20311003", "2031-02-29", "2031/10/03", False])
def test_every_nonempty_row_date_is_checked_including_interior_dates(bad):
    data = rows(1, 2) + [("operator", bad, "edit", "ORG A")] + rows(4, 5)
    with pytest.raises(ValueError):
        ct.verified_rows([data], 100, [day(6)])


def test_row_after_export_day_blocks_assessment_and_cannot_supply_verified_evidence():
    data = [rows(1, 2, 3, 4, 5, 7)]
    result = assess_pair(data, limit=100, exported_on=[day(6)])
    assert not result["ready"] and result["blocking"][0]["days"] == [day(7)]
    with pytest.raises(ValueError, match="after its export"):
        ct.verified_rows(data, 100, [day(6)])


def test_quiet_day_evidence_cannot_overrule_a_dated_row():
    result = assess_pair(PAIR, no_activity_days=iter([day(3)]))
    assert not result["ready"] and result["blocking"][0]["days"] == [day(3)]


@pytest.mark.parametrize("kwargs", [
    {"limit": 0}, {"limit": True}, {"max_gap_days": -1}, {"max_gap_days": 1.5},
    {"exported_on": [day(5), "20311006"]}, {"no_activity_days": ["20311003"]},
    {"accepted_gaps": [(day(6), day(5))]}, {"accepted_gaps": [(day(5),)]},
])
def test_invalid_options_are_rejected(kwargs):
    with pytest.raises(ValueError):
        assess_pair(PAIR, **kwargs)
