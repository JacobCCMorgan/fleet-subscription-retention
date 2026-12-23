"""Synthetic counterexamples for partial updates, identity checks and one-pass exports."""
import re
from dataclasses import replace

import pytest

from conftest import make_row
from dialect import DIALECT, log_row
from fsr.changelog import (
    candidate_pairs, clean_org, count_units, exchange_groups, normalise_org, normalise_unit,
    organisations_named, pair_log_line, parse, transfer_groups, whole_rows,
)


def update(body, dialect=DIALECT):
    return parse("EDIT UNIT U1 | " + body, dialect)


def test_a_gap_does_not_hide_valid_changes_or_look_like_a_clean_update():
    event = update("state=active>unpaid; ?? lost text ??; end_day=2031-08-20>2032-08-20")
    assert event.changes == (("status", "active", "unpaid"), ("expiry", "2031-08-20", "2032-08-20"))
    assert event.unrecognised == ((None, None, "?? lost text ??"),)
    assert event.unparsed == ("?? lost text ??",)


@pytest.mark.parametrize("body", ["expiry moved to next year by phone", "memo=x;y>z"])
def test_a_wholly_unreadable_update_preserves_the_unmatched_text(body):
    event = update(body)
    assert event.kind == "update" and not event.changes
    assert event.unparsed == (body,) and event.unrecognised
    assert event != update("")


def test_gaps_and_unknown_fields_keep_their_written_order():
    event = update("lost; note=a>b; start_day=a>b; state=active>active; more")
    assert event.unrecognised == ((None, None, "lost"), ("note", "a", "b"), (None, None, "more"))
    assert event.unparsed == ("lost", "more")
    assert event.changes == (("status", "active", "active"),)


def test_separators_are_explicit_and_skipped_lines_are_never_scanned():
    assert not update(" ; ;\t; ").unrecognised
    assert update(" | ").unparsed == ("|",)
    assert not update(" | ", replace(DIALECT, separators="|")).unrecognised
    event = update("lost; secret=x>y; state=active>deleted")
    assert event.kind == "not parsed" and not event.unrecognised and not event.changes


def test_a_partial_update_pattern_does_not_hide_trailing_text():
    pattern = re.compile(r"^EDIT UNIT (?P<unit>\S+) \| (?P<changes>[^;]+);")
    event = update("state=active>deleted; lost", replace(DIALECT, update=pattern))
    assert event.changes == (("status", "active", "deleted"),)
    assert event.unparsed == ("lost",)


@pytest.mark.parametrize("missing", [None, "", " \t", "N/A", "unknown", "not   available", "--", "undefined"])
def test_missing_or_placeholder_keys_are_not_evidence_even_when_both_sides_agree(missing):
    assert pair_log_line("ORG A", missing, [make_row(unit=missing)])[0] is None
    assert pair_log_line(missing, "U1", [make_row(org=missing)])[0] is None
    assert organisations_named(missing, [make_row(org=missing)]) == set()


def test_missing_columns_do_not_hide_the_actual_match():
    target = make_row(org="ORG A (123)", unit="U2")
    rows = [make_row(org=None), {"unit": "U2"}, {"org": "ORG A (123)"}, target]
    assert pair_log_line("ORG A", "U2", iter(rows))[0] is target
    assert organisations_named("ORG A", iter(rows)) == {"ORG A (123)"}


def test_canonical_keys_match_both_ways_while_the_input_row_stays_intact():
    target = make_row(org=" org  a\t(123) ", unit=" truck\t  2 ")
    assert pair_log_line(" OrG\t A ", "TrucK 2", [target])[0] is target
    assert target["org"] == " org  a\t(123) " and target["unit"] == " truck\t  2 "
    assert normalise_org(target["org"]) == "ORG A (123)"
    assert clean_org(target["org"]) == "ORG A"
    assert normalise_unit("0") == "0"


def test_normalisation_cannot_break_a_tie_or_choose_between_organisations():
    rows = [make_row(org="Org A (1)", unit="u1"), make_row(org="ORG  A (1)", unit="U1")]
    assert pair_log_line("ORG A", "U1", rows) == (None, "several rows by organisation + unit")
    rows.append(make_row(org="org a (2)", unit="U2"))
    assert organisations_named("ORG A", iter(rows)) == {"ORG A (1)", "ORG A (2)"}
    assert pair_log_line("org a", "u2", rows) == (None, "the name stands for several organisations on the list")


@pytest.mark.parametrize("suffix", ["(123-4)", "(X 1)"])
def test_the_log_name_does_not_gain_a_guessed_alias(suffix):
    row = make_row(org="ORG A " + suffix)
    assert pair_log_line("ORG A", "U1", [row]) == (None, "organisation not on the list")
    assert pair_log_line("ORG A " + suffix, "U1", [row])[0] is row


@pytest.mark.parametrize("name", ["A\u00a0B", "A\nB", "A\vB", "\uff21 B"])
def test_unreviewed_company_text_stops_matching(name):
    with pytest.raises(ValueError, match="ASCII"):
        pair_log_line(name, "U1", [make_row()])
    with pytest.raises(ValueError, match="ASCII"):
        organisations_named("ORG A", [make_row(org=name)])


def test_both_iterator_levels_are_counted_once_and_repeated_rows_retain_their_weight():
    a = log_row("2031-08-05", "A")
    b = log_row("2031-08-06", "B")
    skip = log_row("2031-08-07", "skip")
    exports = [[a, a, b, skip], [a, b, b, b], []]
    result = count_units((iter(rows) for rows in exports), lambda row: row != skip)
    assert result == {"rows per export": [3, 4, 0], "distinct whole rows": 2, "rows keeping the largest multiplicity": 5}


def test_grouping_normalises_day_and_name_without_losing_repeats_or_empty_keys():
    rows = [
        log_row(None, "UNIT u1 RETIRED BY SWAP", "org  a"),
        log_row("", "UNIT U1 RETIRED BY SWAP", "ORG A"),
        log_row("2031-08-05", "UNIT u1 RETIRED BY SWAP"),
        log_row("2031-08-05", "UNIT U2 STARTED BY SWAP", "org\ta"),
        log_row("2031-08-05", "UNIT -- STARTED BY SWAP", "Org A"),
    ]
    groups = exchange_groups(iter(rows), DIALECT)
    assert len(whole_rows(rows)) == 5
    assert groups == [
        {"day": "", "org": "ORG A", "out": ["U1", "U1"], "in": []},
        {"day": "2031-08-05", "org": "ORG A", "out": ["U1"], "in": ["", "U2"]},
    ]
    assert candidate_pairs(iter(groups)) == {"groups": 2, "rows": 5, "candidate pairs": 1, "sizes": {"2+0": 1, "1+2": 1}}


def test_transfer_groups_keep_undated_and_missing_names_visible():
    rows = [log_row(None, "MOVE OUT UNIT u1 to ORG B", None), log_row("", "MOVE OUT UNIT U1 to ORG B", "org  a")]
    assert transfer_groups(rows, DIALECT) == [{"day": "", "unit": "U1", "out": ["", "ORG A"], "in": []}]


@pytest.mark.parametrize("day", ["20310203", "2031-02-30", "2031-8-01", False])
def test_a_malformed_date_cannot_be_silently_treated_as_undated(day):
    with pytest.raises(ValueError):
        exchange_groups([log_row(day, "UNIT U1 RETIRED BY SWAP")], DIALECT)


def test_unknown_fields_keep_their_evidence_even_when_nothing_changed():
    unchanged = update("memo=x>x")
    assert unchanged.unrecognised == (("memo", "x", "x"),)
    assert not unchanged.needs_review
    assert not update("memo=null>undefined").needs_review
    assert update("memo=x>y").needs_review
    assert update("memo=x>x; incomplete").needs_review


@pytest.mark.parametrize("suffix", ["(55)", "()"])
@pytest.mark.parametrize("other_unit", ["U1", "U2"])
def test_literal_name_blocks_a_competing_projection_even_if_the_unit_is_unique(suffix, other_unit):
    name = "ORG A " + suffix
    literal = make_row(org=name, unit=other_unit)
    projected = make_row(org=name + " (7)", unit="U1")
    assert clean_org(projected["org"]) == name
    assert normalise_org(projected["org"]) == name + " (7)"
    for rows in ([literal, projected], [projected, literal]):
        assert organisations_named(name, iter(rows)) == {name, name + " (7)"}
        assert pair_log_line(name, "U1", iter(rows)) == (
            None, "the name stands for several organisations on the list")
    assert pair_log_line(name, other_unit, [literal])[0] is None


@pytest.mark.parametrize("name", ["55", "(55)", "( 55 )", "()"])
def test_a_number_or_an_empty_suffix_cannot_identify_an_organisation_by_itself(name):
    row = make_row(org=name + " (7)")
    assert not organisations_named(name, [row])
    assert pair_log_line(name, row["unit"], [row])[0] is None
    assert normalise_org(row["org"]) == row["org"]
