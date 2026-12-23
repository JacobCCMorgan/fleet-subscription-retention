"""Continuity of a latest-N-rows export."""
from dialect import log_row
from fsr.continuity import complete_days, coverage, link


def day_rows(day, n, tag=""):
    return [log_row(day, f"EDIT UNIT U{i}{tag} | state=active>unpaid") for i in range(n)]


OLDER = day_rows("2031-08-01", 2) + day_rows("2031-08-02", 3) + day_rows("2031-08-03", 2) + day_rows("2031-08-04", 1)
NEWER = day_rows("2031-08-02", 1) + day_rows("2031-08-03", 2) + day_rows("2031-08-04", 4) + day_rows("2031-08-05", 2) + day_rows("2031-08-06", 1)


def test_the_cut_first_day_and_the_day_of_the_export_are_not_complete():
    assert complete_days(OLDER, limit=8, exported_on="2031-08-04") == ["2031-08-02", "2031-08-03"]
    # an export below the row limit was not cut: its first day counts
    assert complete_days(OLDER, limit=100, exported_on="2031-08-04") == ["2031-08-01", "2031-08-02", "2031-08-03"]
    # without knowing the limit or the export day, both ends are dropped
    assert complete_days(OLDER) == ["2031-08-02", "2031-08-03"]


def test_two_exports_are_linked_by_identical_shared_complete_days():
    got = link(OLDER, NEWER, limit=8, older_exported_on="2031-08-04", newer_exported_on="2031-08-06")
    # 08-02 is the cut first day of the newer export, 08-04 the export day of the older one: only 08-03 is shared
    assert got["shared complete days"] == ["2031-08-03"] and got["linked"] is True


def test_a_shared_day_with_another_multiplicity_breaks_the_link():
    newer = NEWER + day_rows("2031-08-03", 1)          # one row of 08-03 now occurs twice
    got = link(OLDER, newer, limit=8, older_exported_on="2031-08-04", newer_exported_on="2031-08-06")
    assert got["linked"] is False and got["days that differ"] == {"2031-08-03": {"only in the older": 0, "only in the newer": 1}}


def test_exports_without_a_shared_complete_day_are_not_linked():
    late = day_rows("2031-08-04", 3) + day_rows("2031-08-05", 3) + day_rows("2031-08-06", 2)
    got = link(OLDER, late, limit=8, older_exported_on="2031-08-04", newer_exported_on="2031-08-06")
    assert got["shared complete days"] == [] and got["linked"] is False


def test_coverage_of_a_chain_names_days_that_no_export_holds_completely():
    late = day_rows("2031-08-04", 3) + day_rows("2031-08-05", 3) + day_rows("2031-08-06", 2)
    got = coverage([OLDER, late], limit=8, exported_on=["2031-08-04", "2031-08-06"])
    assert (got["covered from"], got["covered through"]) == ("2031-08-02", "2031-08-05")
    assert got["every neighbouring pair linked"] is False
    # 08-04 was the export day of the older file and the cut first day of the later one
    assert got["days seen but never complete"] == ["2031-08-04"]


def test_undated_rows_do_not_enter_the_day_checks():
    rows = OLDER + [log_row("", "something without a date")]
    assert complete_days(rows, limit=9, exported_on="2031-08-04") == ["2031-08-02", "2031-08-03"]
