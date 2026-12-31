"""Hand counts for a synthetic month. No network, files or audit extras needed."""
from dataclasses import replace
from itertools import product

import pytest

from fsr.renewal.summary import Bounds, Decision, Rate, Share, rate, summarise


def cohort():
    return (
        Decision("A1", "A", "renewed", "new term"),
        Decision("A2", "A", "renewed", "new term"),
        Decision("B1", "B", "not renewed", "returned"),
        Decision("B2", "B", "not renewed", "returned"),
        Decision("C1", "C", "renewed", "new term"),
        Decision("C2", "C", "not renewed", "returned"),
        Decision("D1", "D", "not renewed", "closed"),
        Decision("D2", "D", "pending", "billing", ("review", "check")),
        Decision("E1", "E", "renewed", "new term"),
        Decision("E2", "E", "extended", "extension", ("review",)),
        Decision("F1", "F", "immature", "wait"),
        Decision("G1", "G", "pending", "billing"),
        Decision("G2", "G", "immature", "wait"),
        Decision("H1", "H", "renewed", "new term"),
        Decision("I1", "I", "pending", "review"),
    )


def check_table(table, counts, total, known, event, high):
    assert (table.counts, table.total, table.known) == (counts, total, known)
    assert table.all_rates == {label: rate(k, total) for label, k in counts.items()}
    assert table.known_rates == {label: rate(k, known) for label, k in counts.items()
                                 if label not in ("pending", "undecided", "immature")}
    low = counts[event]
    assert table.bounds == {event: Bounds(Share(low, total, low / total if total else None),
                                          Share(high, total, high / total if total else None))}


def test_denominators_and_limits():
    report = summarise(cohort())
    assert report == summarise(list(reversed(cohort())))
    assert report.outcomes == {"renewed": 5, "not renewed": 4, "pending": 3, "extended": 1, "immature": 2}
    check_table(report.subscriptions, {"renewed": 5, "not renewed": 4, "pending": 4, "immature": 2},
                15, 9, "renewed", 11)
    assert report.firms == {"A": "all renewed", "B": "none renewed", "C": "partly renewed",
                            "D": "undecided", "E": "undecided", "F": "immature",
                            "G": "undecided", "H": "all renewed", "I": "undecided"}
    check_table(report.organisations, {"all renewed": 2, "none renewed": 1, "partly renewed": 1,
                                       "undecided": 4, "immature": 1}, 9, 4, "all renewed", 6)
    assert report.reasons == {"new term": 5, "returned": 3, "closed": 1, "billing": 2,
                              "extension": 1, "wait": 2, "review": 1}
    assert report.flags == {"review": 2, "check": 1}
    for label, reason, count, companies in [("pending", "billing", 2, 2), ("not renewed", "returned", 3, 2)]:
        cell = report.reason_rates[label, reason]
        assert (cell.overall, cell.within, cell.organisations) == (rate(count, 15), rate(count, 4), companies)


def test_group_does_not_reclassify_its_firms():
    group = summarise(cohort(), keys=frozenset(["A1", "C1", "D2", "E1", "F1", "G2"]))
    check_table(group.subscriptions, {"renewed": 3, "not renewed": 0, "pending": 1, "immature": 2},
                6, 3, "renewed", 6)
    check_table(group.organisations, {"all renewed": 1, "none renewed": 0, "partly renewed": 1,
                                      "undecided": 3, "immature": 1}, 6, 2, "all renewed", 4)
    assert group.firms == {"A": "all renewed", "C": "partly renewed", "D": "undecided",
                           "E": "undecided", "F": "immature", "G": "undecided"}
    assert group.flags == {"review": 1, "check": 1}
    assert group.outcomes == {"renewed": 3, "not renewed": 0, "pending": 1, "extended": 0, "immature": 2}
    assert group.reasons == {"new term": 3, "billing": 1, "wait": 2}
    billing = group.reason_rates["pending", "billing"]
    assert (billing.overall, billing.within, billing.organisations) == (rate(1, 6), rate(1, 1), 1)
    absent = group.reason_rates["not renewed", "returned"]
    assert (absent.overall, absent.within, absent.organisations) == (rate(0, 6), rate(0, 0), 0)
    assert group.reason_rates["pending", "extension"].within == rate(0, 1)


def test_no_denominator_and_reused_reason():
    empty = summarise(())
    check_table(empty.subscriptions, {"renewed": 0, "not renewed": 0, "pending": 0, "immature": 0},
                0, 0, "renewed", 0)
    assert not empty.reason_rates
    no_selection = summarise(cohort(), keys=set())
    assert no_selection.subscriptions == empty.subscriptions
    assert no_selection.organisations == empty.organisations
    assert len(no_selection.reason_rates) == 7
    assert all(cell.within == rate(0, 0) for cell in no_selection.reason_rates.values())
    rows = (Decision("a", "X", "pending", "unavailable"), Decision("b", "Y", "immature", "unavailable"))
    held = summarise(rows)
    assert held.subscriptions.known_rates["renewed"] == Rate(0, 0, None, None, None)
    assert held.organisations.known_rates["partly renewed"] == Rate(0, 0, None, None, None)
    assert held.reasons == {"unavailable": 2}
    assert held.reason_rates["pending", "unavailable"].within == rate(1, 1)
    assert held.reason_rates["immature", "unavailable"].overall == rate(1, 2)


def test_all_small_firm_outcomes_and_feasible_resolutions():
    choices = ("renewed", "not renewed", "immature", "extended", "pending")
    for size in range(1, 4):
        for states in product(choices, repeat=size):
            rows = tuple(Decision(str(i), "group", x, "case") for i, x in enumerate(states))
            report = summarise(rows)
            expected = ("undecided" if "extended" in states or "pending" in states else
                        "immature" if "immature" in states else
                        "all renewed" if states.count("renewed") == size else
                        "none renewed" if states.count("not renewed") == size else "partly renewed")
            assert report.firms == {"group": expected}
            completions = product(*[(x,) if x in choices[:2] else choices[:2] for x in states])
            possible = {int(all(x == "renewed" for x in c)) for c in completions}
            bounds = report.organisations.bounds["all renewed"]
            assert (bounds.lower.count, bounds.upper.count) == (min(possible), max(possible))


@pytest.mark.parametrize("k,n,lo,hi", [
    (0, 1, 0, 0.7934506856227626),
    (1, 1, 0.20654931437723745, 1),
    (2, 4, 0.15003898915214947, 0.8499610108478506),
    (3, 5, 0.2307242812760129, 0.8823792257673522),
    (2, 5, 0.1176207742326478, 0.7692757187239871),
])
def test_wilson(k, n, lo, hi):
    estimate = rate(k, n)
    assert (estimate.count, estimate.denominator, estimate.value) == (k, n, k / n)
    assert (estimate.lower, estimate.upper) == pytest.approx((lo, hi), rel=0, abs=1e-12)
    assert rate(0, 3).lower == 0
    assert rate(3, 3).upper == 1


@pytest.mark.parametrize("k,n", [(-1, 1), (2, 1), (0, -1), (1, 0), (True, 1), (0, False), (1.0, 5), (1, 2.0)])
def test_invalid_counts(k, n):
    with pytest.raises(ValueError):
        rate(k, n)


@pytest.mark.parametrize("change", [
    {"key": ""}, {"org": None}, {"reason": " "}, {"reason": ""}, {"key": "a "}, {"org": " x"},
    {"outcome": "unknown"}, {"flags": "check"}, {"flags": ["ok"]}, {"flags": ("a", "a")},
    {"flags": ("",)}, {"flags": (None,)}, {"flags": (" x",)},
])
def test_invalid_decision(change):
    with pytest.raises(ValueError):
        replace(cohort()[0], **change)


def test_bad_cohort_or_selection():
    for invalid in (None, {}, (1,), [cohort()[0], None]):
        with pytest.raises(ValueError):
            summarise(invalid)
    for bad_keys in ("A1", ["A1"], {"A1", "absent"}, {"absent"}):
        with pytest.raises(ValueError):
            summarise(cohort(), keys=bad_keys)
    with pytest.raises(ValueError, match="duplicate"):
        summarise(cohort() + (replace(cohort()[0], org="different"),), keys={"H1"})
