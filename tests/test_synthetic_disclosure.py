"""Synthetic fixed strata, whole-cohort outcomes and disclosure counterexamples."""

from dataclasses import replace
from datetime import date, timedelta
from itertools import product

import pytest

from fsr.renewal.disclosure import Band, bands, protect, stratify
from fsr.renewal.roster import Member
from fsr.renewal.summary import Decision


def block(tag, firms, days=3, years=1):
    day = date(2033, 6, 28)
    return [
        Member(key=f"{tag}-{i}", org=f"company-{firm}", days=days, years=years,
               expiry=day + timedelta(days=days), vin=f"vin-{tag}-{i}", unit=None,
               serial=None, contract=None if years is None else day.replace(year=day.year - years))
        for i, firm in enumerate(firms)
    ]


def expected(label, members):
    return Band(label, frozenset(m.key for m in members), frozenset(m.org for m in members))


def test_size_counts_only_local_subscriptions_and_requires_both_groups():
    single = block("a", range(5))
    many = block("b", range(5, 10)) + block("c", range(5, 10)) + block("d", [5])
    rows = single + many
    assert bands(rows, "size") == (
        expected("1 subscription", single), expected("2+ subscriptions", many)
    )
    for sparse in (single, many, rows[1:], [m for m in rows if m.org != "company-9"]):
        assert bands(sparse, "size") == (expected("overall", sparse),)


def test_expiry_limits_and_repeated_companies_in_different_bands():
    rows = [m for day in (3, 12, 13, 22, 23, 33) for m in block(day, range(5), day)]
    assert bands(reversed(rows), "days") == (
        expected("3-12 days", rows[:10]),
        expected("13-22 days", rows[10:20]),
        expected("23-33 days", rows[20:]),
    )


@pytest.mark.parametrize("left,right,merge_left", [(5, 5, True), (5, 7, True), (7, 5, False)])
def test_compare_distinct_firms_then_break_ties_to_left(left, right, merge_left):
    first = block("a", range(left)) + block("b", range(left))
    middle = block("c", range(4), 15)
    last = block("d", range(right), 24)
    result = bands(first + middle + last, "days")
    if merge_left:
        assert result == (expected("3-12 days + 13-22 days", first + middle),
                          expected("23-33 days", last))
    else:
        assert result == (expected("3-12 days", first),
                          expected("13-22 days + 23-33 days", middle + last))


def test_union_not_sum_and_restart_at_first_sparse_group():
    first = block("a", [0, 1, 2])
    middle = block("b", [1, 2, 3], 16)
    last = block("c", range(5), 32)
    rows = first + middle + last
    # Three plus three with two overlaps reaches four companies, so no split survives.
    assert bands(rows, "days") == (expected("overall", rows),)
    extra = block("d", [4], 16)
    assert bands(rows + extra, "days") == (
        expected("3-12 days + 13-22 days", first + middle + extra), expected("23-33 days", last)
    )
    assert bands(last, "days") == (expected("overall", last),)


def test_missing_tenure_is_never_an_adjacent_known_band():
    known = [block(i, range(5), years=i) for i in range(4)]
    known[-1] += block("senior", range(5), years=8)
    rows = sum(known, [])
    missing = block("m", range(5), years=None)
    for absent in ([], missing[:4], missing[:4] + block("repeat", [1], years=None)):
        assert bands(rows + absent, "tenure") == (expected("overall", rows + absent),)
    assert bands(rows + missing, "tenure") == (
        expected("0 years", known[0]), expected("1 year", known[1]),
        expected("2 years", known[2]), expected("3+ years", known[3]),
        expected("unknown", missing),
    )
    sparse = block("few", [8], years=3)
    assert bands(sum(known[:3], []) + sparse + missing, "tenure") == (
        expected("0 years", known[0]), expected("1 year", known[1]),
        expected("2 years + 3+ years", known[2] + sparse), expected("unknown", missing),
    )
    assert bands(missing, "tenure") == (expected("overall", missing),)


def test_first_sparse_merge_changes_the_next_neighbour_choice():
    a = block("a", [5], years=0)
    b = block("b", range(5), years=1)
    c = block("c", [6], years=2)
    d = block("d", range(5), years=3)
    u = block("u", range(5), years=None)
    # c would go left on an initial tie, but joining a to b gives six on its left.
    assert bands(u + c + b + d + a, "tenure") == (
        expected("0 years + 1 year", a + b), expected("2 years + 3+ years", c + d),
        expected("unknown", u),
    )


def test_whole_company_outcome_and_different_local_subscription_outcomes():
    first = block("a", range(5))
    other = block("b", range(5), 17) + block("c", range(5), 27)
    rows = first + other
    results = [Decision(m.key, m.org, "renewed" if m in first else "not renewed", "sample")
               for m in rows]
    tables = stratify(iter(rows), reversed(results), "days")
    assert [b for b, _ in tables] == list(bands(rows, "days"))
    assert [s.subscriptions.counts["renewed"] for _, s in tables] == [5, 0, 0]
    assert [s.organisations.counts["partly renewed"] for _, s in tables] == [5, 5, 5]
    assert stratify(rows, results, "size")[0][1].organisations.total == 5
    for bad in (results[:-1], results + results[:1], [replace(results[0], org="other"), *results[1:]]):
        with pytest.raises(ValueError):
            stratify(rows, bad, "days")


@pytest.mark.parametrize("factor,value", [
    ("days", 2), ("days", 34), ("days", 12.5), ("years", -1), ("years", True),
])
def test_invalid_features(factor, value):
    m = replace(block("a", [1])[0], **{factor: value})
    with pytest.raises(ValueError):
        bands([m], "days" if factor == "days" else "tenure")


def test_membership_and_factor_guards():
    with pytest.raises(ValueError):
        bands(block("a", [1]) * 2, "size")
    with pytest.raises(ValueError):
        bands([], "outcome")
    assert bands([], "tenure") == (expected("overall", []),)


def test_small_complement_blocks_total_rate_and_interval_even_at_zero():
    for small in range(5):
        result = protect({"yes": 12, "no": small}, {"all": ("yes", "no")},
                         {"success": ("yes", "all"), "loss": ("no", "all")})
        assert result.counts == {"yes": 12, "no": "<5", "all": "withheld"}
        assert result.rates == {"success": None, "loss": None}


def test_visible_numerator_and_hidden_complement_even_when_the_total_is_large():
    atoms = {"one": 10, "two": 5, "three": 4}
    result = protect(atoms, {"total": tuple(atoms), "subset": ("one", "two")},
                     {"ratio": ("subset", "total")})
    assert result.counts == {"one": 10, "two": 5, "three": "<5", "total": "withheld",
                             "subset": 15}
    assert result.rates == {"ratio": None}


def test_two_hidden_counts_with_sum_eight_are_both_identified_by_a_total():
    assert [(a, b) for a, b in product(range(5), repeat=2) if a + b == 8] == [(4, 4)]
    atoms = {"one": 12, "two": 4, "three": 4, "four": 20}
    result = protect(atoms, {"all": tuple(atoms), "residual": ("two", "three")},
                     {"one share": ("one", "all")})
    assert result.counts == {"one": 12, "two": "<5", "three": "<5", "four": 20,
                             "all": "withheld", "residual": "withheld"}
    assert result.rates == {"one share": None}


def test_joint_tables_remove_overlapping_equations_but_preserve_safe_measures():
    # Three pairwise totals would give a = (ab + ac - bc) / 2.
    groups = {"ab": ("a", "b"), "ac": ("a", "c"), "bc": ("b", "c"),
              "known": ("d", "e"), "all": ("a", "b", "c", "d", "e")}
    rates = {"overall": ("known", "all"), "known only": ("d", "known"), "zero gap": ("e", "e")}

    def view(a, b, c):
        return protect({"a": a, "b": b, "c": c, "d": 5, "e": 5}, groups, rates)

    ref = view(3, 4, 2)
    assert all(view(*abc) == ref for abc in product(range(5), repeat=3))
    assert ref.counts == {"a": "<5", "b": "<5", "c": "<5", "d": 5, "e": 5,
                          "ab": "withheld", "ac": "withheld", "bc": "withheld",
                          "known": 10, "all": "withheld"}
    assert ref.rates["overall"] is None and ref.rates["zero gap"] is None
    result = ref.rates["known only"]
    assert (result.count, result.denominator, result.value) == (5, 10, 0.5)
    limits = (0.236593090512564, 0.763406909487436)
    assert (result.lower, result.upper) == pytest.approx(limits, abs=1e-12)


@pytest.mark.parametrize("bad", [-1, 4.0, True, None])
def test_counts_are_integers(bad):
    with pytest.raises(ValueError):
        protect({"a": bad}, {}, {})


@pytest.mark.parametrize("groups,rates", [
    ({"a": ("b",)}, {}), ({"g": ()}, {}), ({"g": "ab"}, {}), ({"g": ("b", "b")}, {}),
    ({"g": ("x",)}, {}), ({}, {"r": ("b", "a")}), ({}, {"r": ("a", "x")}),
    ({}, {"r": "aa"}), ({}, {"r": ("a",)}),
])
def test_only_additive_queries_on_a_common_partition(groups, rates):
    with pytest.raises(ValueError):
        protect({"a": 15, "b": 6}, groups, rates)


def test_a_single_cell_subtotal_cannot_disclose_a_small_count():
    groups = {"part": ("a",), "other": ("b",), "total": ("a", "b")}
    for n in range(5):
        display = protect({"a": n, "b": 9}, groups, {"share": ("part", "total")})
        assert display.counts == {"a": "<5", "b": 9, "part": "withheld",
                                  "other": 9, "total": "withheld"}
        assert display.rates["share"] is None
    assert protect({"a": 5, "b": 9}, groups, {}).counts["part"] == 5


def test_merge_order_uses_the_first_undersized_band_even_when_another_is_smaller():
    first = block("A", range(4), years=0)
    second = block("B", range(4, 9), years=1)
    third = block("C", range(9, 12), years=2)
    fourth = block("D", range(12, 18), years=3)
    unknown = block("E", range(18, 23), years=None)
    rows = first + second + third + fourth + unknown
    for roster in (rows, reversed(rows)):
        assert bands(roster, "tenure") == (
            expected("0 years + 1 year", first + second),
            expected("2 years + 3+ years", third + fourth),
            expected("unknown", unknown),
        )
