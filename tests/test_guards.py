"""Inputs that must be refused or held, never silently decided."""
import pytest

from conftest import LIST_DAY, make_row
from fsr import rules, scoring


def test_a_row_without_an_organisation_is_not_paired():
    got = rules.classify(make_row(org=""), [make_row(org="", expiry="2032-08-20")], LIST_DAY)
    assert got["outcome"].startswith("pending: pairing") and "no organisation" in got["found_by"]


def test_inactive_with_an_unknown_device_generation_is_not_called_an_old_device():
    got = rules.classify(make_row(), [make_row(status="inactive")], LIST_DAY)
    assert got["outcome"] == "pending: inactive, device generation not known" and "old device closed" not in got["flags"]
    got = rules.classify(make_row(), [make_row(status="inactive", current_generation=False)], LIST_DAY)
    assert got["outcome"] == "not renewed" and "old device closed" in got["flags"]


def test_an_organisation_without_a_subscription_is_not_all_renewed():
    assert scoring.organisation([]) == scoring.NO_SUBSCRIPTION


def test_one_subscription_cannot_partly_renew():
    assert scoring.organisation_still_possible([], 1) == {scoring.UNDECIDED, "all renewed", "none renewed"}
    assert "partly renewed" in scoring.organisation_still_possible([], 2)
    assert scoring.organisation_still_possible(["renewed"], 1) == {scoring.UNDECIDED, "all renewed", "partly renewed"}
    assert scoring.organisation_still_possible(["renewed", "not renewed"], 1) == {scoring.UNDECIDED, "partly renewed"}


def test_counts_that_cannot_be_are_refused():
    with pytest.raises(ValueError):
        scoring.organisation_still_possible([], 0)
    with pytest.raises(ValueError):
        scoring.organisation_still_possible(["renewed"], -1)
