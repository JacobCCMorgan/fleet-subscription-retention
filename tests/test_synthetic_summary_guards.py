"""Regression checks on the synthetic review and summary contracts."""
from dataclasses import FrozenInstanceError

import pytest

from fsr.renewal.cutoffs import Reading
from fsr.renewal.review import Task, worklist
from fsr.renewal.summary import Decision, rate, summarise


def test_report_fields_cannot_be_reassigned_after_review():
    decision = Decision("A", "Group", "pending", "review")
    report = summarise((decision,))
    table = report.subscriptions
    bounds = table.bounds["renewed"]
    detail = report.reason_rates["pending", "review"]
    task = Task("A", "review", "Check evidence")
    for obj, field in [(decision, "outcome"), (task, "review"), (report, "subscriptions"),
                       (table, "known"), (bounds, "upper"), (bounds.lower, "count"),
                       (detail, "within"), (detail.overall, "denominator")]:
        with pytest.raises(FrozenInstanceError):
            setattr(obj, field, None)


def test_missing_denominator_cannot_hide_a_negative_count():
    with pytest.raises(ValueError, match="invalid numerator"):
        rate(-1, 0)


def test_wilson_limits_stay_inside_unit_interval_without_rounding():
    for denominator in (16, 29):
        assert rate(0, denominator).lower == 0.0
        assert rate(denominator, denominator).upper == 1.0


def test_non_text_reason_fails_before_string_operations():
    with pytest.raises(ValueError, match="trimmed text"):
        Decision("A", "Group", "pending", 1)


def test_reason_rows_have_a_reproducible_order():
    rows = tuple(Decision(str(i), "Group", "pending", f"review {i:02d}") for i in range(20))
    report = summarise(tuple(reversed(rows)))
    assert list(report.reason_rates) == [("pending", d.reason) for d in rows]


def test_review_routes_require_a_reason_prefix_and_preserve_missing_evidence():
    def held(key, reason, flags):
        return Reading(key, "Group", "common", "2035-08-31", "2035-08-30",
                       "pending", reason, flags, "unresolved", "unchanged")

    note = held("A", "pending: date check (previously pending: pairing)", ())
    incomplete = held("B", "pending: incomplete row", ("old device closed",))
    # Even contradictory input must not turn a missing-evidence hold into a replacement task.
    assert worklist((note, incomplete)) == (
        Task("A", note.reason, "Verify activation and dates"),
        Task("B", incomplete.reason, "Complete the snapshot"),
    )
