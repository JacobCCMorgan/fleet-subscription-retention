"""Run a self-contained example. Every record is fictional."""
import json

from .cohort import score_cohort
from .scoring import score_row


def run():
    cohort = [
        dict(org=org, unit=unit, status="active", expiry=expiry)
        for org, unit, expiry in [
            ("A", "one", "2031-08-03"),
            ("A", "two", "2031-08-17"),
            ("B", "one", "2031-08-10"),
            ("C", "one", "2031-08-31"),
            ("D", "one", "2031-08-15"),
            ("E", "one", "2031-08-11"),
        ]
    ]
    early = [
        dict(cohort[0], expiry="2032-08-03"),
        dict(cohort[1], status="deleted"),
        dict(cohort[2], expiry="2032-08-10"),
        dict(cohort[3], expiry="2031-10-15"),
        dict(cohort[4], expiry="2032-08-15"),
        dict(cohort[5], status="deleted"),
    ]
    complete = [dict(row) for row in early]
    complete[2]["status"] = "unpaid"
    snapshots = {"2031-09-25": early, "2031-10-01": complete}
    day, comparison = score_row(cohort[2], snapshots)
    result = score_cohort("2031-08", cohort, snapshots)
    decisions = result.pop("details")
    return {
        "synthetic": True,
        "monthly": result,
        "one_subscription": {
            "row_cutoff": day,
            "row_outcome": comparison["outcome"],
            "month_outcome": decisions[2]["outcome"],
        },
    }


if __name__ == "__main__":
    print(json.dumps(run(), indent=2, sort_keys=True))
