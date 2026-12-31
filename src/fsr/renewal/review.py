"""Convert one complete reading to analysis rows and route common-cutoff exceptions."""
from dataclasses import dataclass

from .cutoffs import Reading
from .summary import Decision


@dataclass(frozen=True)
class Task:
    key: str
    reason: str
    review: str


def decisions(readings: tuple[Reading, ...]) -> tuple[Decision, ...]:
    """Keep the detailed outcome and selected flags when changing grain."""
    if len({r.mode for r in readings}) != 1:
        raise ValueError("expected exactly one reading mode")
    if len({r.key for r in readings}) != len(readings):
        raise ValueError("duplicate subscription")
    return tuple(Decision(r.key, r.org, r.outcome, r.reason, r.flags) for r in readings)


def _route(row):
    if row.reason in ("pending: unpaid", "pending: suspended"):
        return "Check billing status"
    if row.reason.startswith("pending: pairing") or row.reason == "pending: vehicle exchange on record":
        return "Reconcile identities"
    if row.reason == "pending: incomplete row":
        return "Complete the snapshot"
    if "old device closed" in row.flags:
        return "Check device replacement"
    if row.outcome == "not renewed":
        return "Verify closure evidence"
    if row.outcome == "extended":
        return "Recheck the short extension"
    return "Verify activation and dates"


def worklist(readings: tuple[Reading, ...]) -> tuple[Task, ...]:
    """Private checks only. No payment, contact or intervention is inferred."""
    rows = decisions(readings)
    if readings[0].mode != "common" or len({r.snapshot for r in readings}) != 1:
        raise ValueError("only one common snapshot may produce work")
    return tuple(Task(d.key, d.reason, _route(d)) for d in rows
                 if d.outcome in ("pending", "extended", "not renewed"))
