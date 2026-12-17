"""Scoring by month and by row, and how subscriptions add up to an organisation."""
import pytest

from conftest import make_row
from fsr.scoring import UNDECIDED, first_complete_list, month_maturity_day, organisation, organisation_still_possible, score_month, score_row

BASE = make_row()
# the record looked renewed on the first snapshot and was changed afterwards
TWO_LISTS = {"2031-09-25": [make_row(expiry="2032-08-20")], "2031-10-05": [make_row(expiry="2032-08-20", status="deleted")]}

ORGANISATIONS = [
    ("two renewed, one not renewed", ["renewed", "renewed", "not renewed"], "partly renewed"),
    ("one renewed, one unpaid", ["renewed", "pending: unpaid"], UNDECIDED),
    ("a swap-only row alone", ["pending: expired but still active"], UNDECIDED),
    ("all renewed", ["renewed", "renewed"], "all renewed"),
    ("none renewed", ["not renewed"], "none renewed"),
    ("one immature among renewed", ["renewed", "immature"], UNDECIDED),
    ("one extended among not renewed", ["not renewed", "extended"], UNDECIDED),
]


@pytest.mark.parametrize("name,outcomes,expected", ORGANISATIONS, ids=[c[0] for c in ORGANISATIONS])
def test_organisation_outcome(name, outcomes, expected):
    assert organisation(outcomes) == expected


STILL_POSSIBLE = [
    ("one known not renewed, two unknown: 'all renewed' is no longer possible", ["not renewed"], 2, {"none renewed", "partly renewed", UNDECIDED}),
    ("one known renewed, one unknown", ["renewed"], 1, {"all renewed", "partly renewed", UNDECIDED}),
    ("one known unpaid, one unknown: only undecided is left", ["pending: unpaid"], 1, {UNDECIDED}),
    ("nothing known, one unknown: a single subscription cannot partly renew", [], 1, {"all renewed", "none renewed", UNDECIDED}),
    ("nothing known, two unknown", [], 2, {"all renewed", "none renewed", "partly renewed", UNDECIDED}),
    ("everything known", ["renewed", "not renewed"], 0, {"partly renewed"}),
]


@pytest.mark.parametrize("name,known,unknown,expected", STILL_POSSIBLE, ids=[c[0] for c in STILL_POSSIBLE])
def test_what_an_organisation_can_still_become(name, known, unknown, expected):
    assert organisation_still_possible(known, unknown) == expected


def test_by_month_reads_the_first_snapshot_covering_the_whole_month():
    # the month matures on 09-30; the first snapshot covering it is the one of 10-05
    assert month_maturity_day("2031-08").isoformat() == "2031-09-30"
    day, result = score_month(BASE, TWO_LISTS, "2031-08")
    assert (day, result["outcome"]) == ("2031-10-05", "pending: contradiction (extended, not active)")


def test_by_row_reads_earlier_and_can_disagree_with_by_month():
    # the row matured on 09-19 and is read on 09-25, before the record changed
    day, result = score_row(BASE, TWO_LISTS)
    assert (day, result["outcome"]) == ("2031-09-25", "renewed")


def test_by_month_is_not_scored_before_a_snapshot_covers_the_month():
    assert score_month(BASE, {"2031-09-25": TWO_LISTS["2031-09-25"]}, "2031-08") == (None, None)
    assert first_complete_list("2031-08", ["2031-09-30", "2031-10-01"]) == "2031-10-01"


def test_month_maturity_handles_month_ends():
    assert month_maturity_day("2032-02").isoformat() == "2032-03-30"      # leap year
    assert month_maturity_day("2031-02").isoformat() == "2031-03-30"
    assert month_maturity_day("2031-07").isoformat() == "2031-08-30"
