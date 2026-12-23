"""Continuity counted on calendar days: each way a chain of latest-N-rows exports can fail, one test each."""
from dialect import log_row
from fsr import continuity as ct


def days(numbers, tag=""):
    return [log_row(f"2031-10-{n:02d}", f"EDIT UNIT U{n}{tag} | state=active>unpaid") for n in numbers]


def test_a_day_without_a_row_inside_an_export_is_a_complete_calendar_day():
    assert ct.complete_days(days([1, 2, 3, 5, 6])) == ["2031-10-02", "2031-10-03", "2031-10-04", "2031-10-05"]


def test_an_export_made_later_is_complete_through_the_day_before_it():
    # the newest row is of 10-03, the export was made on 10-06: 10-04 and 10-05 ended without a row
    assert ct.complete_days(days([1, 2, 3]), limit=100, exported_on="2031-10-06") == [f"2031-10-0{n}" for n in range(1, 6)]


def test_a_day_missing_from_one_export_only_breaks_the_link():
    got = ct.link(days([1, 2, 3, 4, 5, 6]), days([2, 3, 5, 6, 7]))
    assert got["linked"] is False
    assert got["days that differ"] == {"2031-10-04": {"only in the older": 1, "only in the newer": 0}}


def test_a_day_missing_from_both_exports_is_open_and_not_taken_as_a_quiet_day():
    older, newer = days([1, 2, 3, 5, 6]), days([2, 3, 5, 6, 7])
    assert ct.link(older, newer)["shared days without a row in either"] == ["2031-10-04"]
    got = ct.coverage([older, newer])
    assert got["complete days without a row in any export"] == ["2031-10-04"]
    assert got["days seen but never complete"] == ["2031-10-04"]
    # with separate evidence that nothing happened that day, it is no longer open
    assert ct.coverage([older, newer], no_activity_days=["2031-10-04"])["days seen but never complete"] == []


def test_two_exports_with_days_between_them_that_neither_holds():
    got = ct.coverage([days([1, 2, 3, 4]), days([9, 10, 11, 12])])
    assert got["every neighbouring pair linked"] is False
    assert got["days no export holds completely"] == [f"2031-10-{n:02d}" for n in range(4, 10)]


def test_another_multiplicity_on_a_shared_day_breaks_the_link():
    got = ct.link(days([1, 2, 3, 4, 5]), days([2, 3, 4, 4, 5, 6]))
    assert got["linked"] is False and list(got["days that differ"]) == ["2031-10-04"]


def test_an_overlap_made_only_of_days_without_a_row_verifies_nothing():
    got = ct.link(days([1, 2, 5, 6]), days([2, 5, 6, 7]))       # shared complete days: 10-03 and 10-04, both empty, and 10-05
    assert got["linked"] is True
    got = ct.link(days([1, 2, 5]), days([2, 5, 6]))             # shared complete days: 10-03 and 10-04 only, both empty
    assert got["shared complete days"] == ["2031-10-03", "2031-10-04"] and got["linked"] is False


def test_readiness_is_not_read_from_the_newest_date():
    older, newer = days([1, 2, 3, 4, 5, 6]), days([2, 3, 5, 6, 7, 8, 9])
    # the newest row is of 10-09 and both files look continuous, but 10-04 is missing from the newer one
    got = ct.assess([older, newer], "2031-10-02", "2031-10-08")
    assert got["ready"] is False
    assert [b["days"] for b in got["blocking"]] == [["2031-10-04"]] and "different rows" in got["blocking"][0]["reason"]


def test_readiness_names_the_days_after_the_last_complete_day():
    got = ct.assess([days([1, 2, 3, 4, 5, 6]), days([3, 4, 5, 6, 7, 8])], "2031-10-02", "2031-10-10")
    assert got["ready"] is False
    assert got["blocking"] == [{"days": ["2031-10-08", "2031-10-09", "2031-10-10"],
                                "reason": "after the last complete day of the newest export",
                                "how to fill": "export again once these days have ended"}]


def test_readiness_names_the_days_before_the_first_complete_day():
    got = ct.assess([days([3, 4, 5, 6]), days([4, 5, 6, 7, 8])], "2031-10-01", "2031-10-07")
    assert [b["days"] for b in got["blocking"]] == [["2031-10-01", "2031-10-02", "2031-10-03"]]


def test_a_chain_that_covers_every_needed_day_with_rows_is_ready():
    got = ct.assess([days([1, 2, 3, 4, 5, 6]), days([3, 4, 5, 6, 7, 8])], "2031-10-02", "2031-10-07")
    assert got["ready"] is True and got["blocking"] == []


def test_a_quiet_day_blocks_until_there_is_separate_evidence():
    older, newer = days([1, 2, 3, 5, 6]), days([2, 3, 5, 6, 7])
    assert ct.assess([older, newer], "2031-10-02", "2031-10-06")["ready"] is False
    assert ct.assess([older, newer], "2031-10-02", "2031-10-06", no_activity_days=["2031-10-04"])["ready"] is True


def test_without_any_export_nothing_is_ready():
    got = ct.assess([], "2031-10-02", "2031-10-03")
    assert got["ready"] is False and got["blocking"][0]["reason"] == "no export with a complete day"


def test_days_of_no_activity_may_be_given_as_a_one_pass_iterable():
    from fsr.continuity import assess
    day = lambda n: f"2031-07-{n:02d}"
    row = lambda n: ("op", day(n), "x", "ORG")
    first = [row(n) for n in range(1, 8)]
    second = [row(n) for n in range(4, 13) if n not in (9, 10)]
    as_list = assess([first, second], day(1), day(11), 30, [day(7), day(12)], no_activity_days=[day(9), day(10)], require_export_days=True)
    as_iterator = assess([first, second], day(1), day(11), 30, [day(7), day(12)], no_activity_days=iter([day(9), day(10)]), require_export_days=True)
    assert as_list["ready"] and as_iterator["ready"] and as_iterator["blocking"] == []


def test_exports_given_as_one_pass_iterables_are_read_once():
    from fsr.continuity import assess
    day = lambda n: f"2031-07-{n:02d}"
    rows = lambda a, b: [("op", day(n), "x", "ORG") for n in range(a, b)]
    lists = assess([rows(1, 8), rows(4, 13)], day(1), day(11), 30, [day(7), day(12)], require_export_days=True)
    iterators = assess(iter([iter(rows(1, 8)), iter(rows(4, 13))]), day(1), day(11), 30, iter([day(7), day(12)]), require_export_days=True)
    assert lists["ready"] and iterators["ready"]
