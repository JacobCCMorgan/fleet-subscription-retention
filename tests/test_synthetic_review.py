from dataclasses import replace

import pytest

from fsr.renewal.cutoffs import Reading
from fsr.renewal.review import Task, decisions, worklist
from fsr.renewal.summary import Decision, summarise


def entry(reason, *flags):
    return Reading("S", "F", "common", "2035-08-31", "2035-08-30", reason.split(":")[0],
                   reason, flags, "organisation + VIN", "unchanged")


@pytest.mark.parametrize("reason,flags,team", [
    ("pending: unpaid", (), "Check billing status"),
    ("pending: suspended", ("device changed",), "Check billing status"),
    ("pending: pairing (collision)", (), "Reconcile identities"),
    ("pending: vehicle exchange on record", (), "Reconcile identities"),
    ("pending: incomplete row", (), "Complete the snapshot"),
    ("not renewed: old device closed", ("old device closed",), "Check device replacement"),
    ("not renewed: deleted", (), "Verify closure evidence"),
    ("extended", (), "Recheck the short extension"),
    ("pending: expired but still active", (), "Verify activation and dates"),
])
def test_one_reason_per_review_item(reason, flags, team):
    row = entry(reason, *flags)
    assert worklist((row,)) == (Task("S", reason, team),)
    assert decisions((row,)) == (Decision("S", "F", row.outcome, reason, flags),)


@pytest.mark.parametrize("mode", ["individual", "conditional"])
def test_no_mixed_or_sensitivity_queues(mode):
    row = entry("pending: unpaid")
    alt = replace(row, key="Y", mode=mode)
    for readings in [(), (row, row), (row, alt), (alt,),
                     (row, replace(row, key="T", snapshot="2035-09-01"))]:
        with pytest.raises(ValueError):
            worklist(readings)
    assert summarise(decisions((alt,))).subscriptions.counts["pending"] == 1


def test_no_work_before_coverage_or_for_renewals():
    assert not worklist((replace(entry("immature"), snapshot=None),))
    yes = entry("renewed", "device changed")
    assert not worklist((yes,))
    no = replace(entry("not renewed: deleted"), key="T")
    assert worklist((yes, no)) == (Task("T", no.reason, "Verify closure evidence"),)
