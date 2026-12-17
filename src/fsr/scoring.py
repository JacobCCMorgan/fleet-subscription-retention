"""When an outcome is read, and how subscriptions add up to an organisation.

Scoring by month: every subscription of an expiry month is scored on the first snapshot that covers the day the whole
month has matured, so that all rows of a month are judged on the same evidence. Scoring each row on the first snapshot
covering its own maturity day is kept for comparison only: a row read earlier can change afterwards.
"""
from __future__ import annotations

import calendar
import datetime as dt

from .rules import DECIDED, GRACE_DAYS, _day, classify, covered_through

UNDECIDED = "undecided (pending, extended or immature inside)"
#: An organisation without a subscription in the group has no joint outcome; it is never "all renewed".
NO_SUBSCRIPTION = "no subscription"


def month_maturity_day(month: str) -> dt.date:
    """The day the last possible expiry of the month ('YYYY-MM') has matured."""
    if not isinstance(month, str):
        raise ValueError("expected YYYY-MM")
    first = _day(month + "-01")
    year, mon = first.year, first.month
    return dt.date(year, mon, calendar.monthrange(year, mon)[1]) + dt.timedelta(days=GRACE_DAYS)


def first_complete_list(month: str, list_days) -> str | None:
    """The first snapshot day covering the day the whole expiry month has matured; None when there is none yet."""
    cutoff = month_maturity_day(month)
    return min((d for d in list_days if covered_through(d) >= cutoff), default=None)


def score_month(base, lists: dict, month: str):
    """Outcome on the first complete snapshot of the month. `lists` maps snapshot day to rows.
    Returns (snapshot day, classification), or (None, None) while no snapshot covers the month."""
    if _day(base.get("expiry")).isoformat()[:7] != month:
        raise ValueError("expiry does not belong to this month")
    day = first_complete_list(month, lists)
    return (day, classify(base, lists[day], day)) if day else (None, None)


def score_row(base, lists: dict):
    """For comparison only: outcome on the first snapshot covering the row's own maturity day."""
    for day in sorted(lists):
        result = classify(base, lists[day], day)
        if result["mature"]:
            return day, result
    return None, None


def organisation(outcomes) -> str:
    """Joint outcome of an organisation from the outcomes of its subscriptions in one expiry group."""
    outcomes = list(outcomes)
    if not outcomes:
        return NO_SUBSCRIPTION
    if any(o not in DECIDED for o in outcomes):
        return UNDECIDED
    if all(o == "renewed" for o in outcomes):
        return "all renewed"
    if all(o == "not renewed" for o in outcomes):
        return "none renewed"
    return "partly renewed"


def organisation_still_possible(known_outcomes, unknown: int) -> set[str]:
    """Joint outcomes an organisation can still reach while `unknown` of its subscriptions have no result.

    A forecast for the organisation has to stay inside this set. Known subscriptions are reported, not forecast.
    "Partly renewed" needs at least one subscription on each side, so an organisation with a single subscription
    can never reach it.
    """
    known_outcomes = list(known_outcomes)
    if type(unknown) is not int or unknown < 0 or not (known_outcomes or unknown):
        raise ValueError("an organisation needs at least one subscription, and a count cannot be negative")
    if unknown == 0:
        return {organisation(known_outcomes)}
    possible = {UNDECIDED}
    if any(o not in DECIDED for o in known_outcomes):
        return possible
    renewed, ended = known_outcomes.count("renewed"), known_outcomes.count("not renewed")
    if not ended:
        possible.add("all renewed")
    if not renewed:
        possible.add("none renewed")
    if (renewed and ended) or ((renewed or ended) and unknown >= 1) or unknown >= 2:
        possible.add("partly renewed")
    return possible
