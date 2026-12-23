"""Vehicle exchanges: held by default; the identity continues only when it can be proven; never guessed."""
import pytest

from conftest import make_row
from fsr.exchange import HELD, classify_with_exchanges, continuation, touching

BASE_LIST, LIST_DAY = "2031-08-02", "2031-09-25"
BASE = make_row(org="ORG A (1)", contract="2029-08-20")
GROUP = {"day": "2031-08-10", "org": "ORG A", "out": ["U1"], "in": ["U9"]}
OLD = make_row(org="ORG A (1)", contract="2029-08-20", status="deleted", serial="")                       # the retired truck
NEW = make_row(org="ORG A (1)", contract="2029-08-20", unit="U9", vin="VIN9", expiry="2032-08-20")        # the created truck, same device


def run(policy, later=(OLD, NEW), groups=(GROUP,), base=BASE, list_day=LIST_DAY):
    return classify_with_exchanges(base, list(later), list_day, list(groups), BASE_LIST, policy)


def test_held_by_default_and_the_snapshot_only_result_is_kept():
    got = run("hold")
    assert (got["outcome"], got["snapshot_only"]) == (HELD, "not renewed")
    assert "vehicle exchange on record" in got["flags"]


def test_proven_continuation_reads_the_outcome_from_the_created_row():
    got = run("continue when proven")
    assert got["outcome"] == "renewed" and got["evidence"] == ["serial agrees", "contract date agrees"]
    assert "identity continued to the created unit" in got["flags"]


@pytest.mark.parametrize("new_row,outcome", [
    (dict(expiry="2031-08-20"), "pending: expired but still active"),      # carried over, not renewed: no new term
    (dict(expiry="2031-08-20", status="deleted", returned="2031-09-01"), "not renewed"),
    (dict(expiry="2031-10-05"), "extended"),
    (dict(expiry="2032-08-20", status="unpaid"), "pending: unpaid"),
])
def test_continuing_the_identity_is_not_a_renewal(new_row, outcome):
    assert run("continue when proven", later=(OLD, dict(NEW, **new_row)))["outcome"] == outcome


NOT_PROVEN = [
    ("two trucks exchanged that day", dict(groups=[{"day": "2031-08-10", "org": "ORG A", "out": ["U1", "U2"], "in": ["U8", "U9"]}]), "more than one truck exchanged that day"),
    ("the logged name stands for two organisations", dict(later=(OLD, NEW, make_row(org="ORG A (2)", unit="U5", vin="VIN5"))), "the logged name does not stand for exactly this organisation"),
    ("the created unit is only on a row of another organisation", dict(later=(OLD, dict(NEW, org="ORG B (7)"))), "the created unit number is not on exactly one other later row"),
    ("only the unit number links the base row to the retired truck", dict(later=(dict(OLD, vin="VIN7"), NEW)), "the VIN of the base row is not on exactly one later row"),
    ("the base row has no VIN", dict(base=dict(BASE, vin="")), "the VIN of the base row is not on exactly one later row"),
    ("the retired unit number is on another truck than the base VIN", dict(later=(dict(OLD, unit="U4"), NEW)), "the retired unit number is not on the row with the base VIN"),
    ("the serial agrees, the contract date does not", dict(later=(OLD, dict(NEW, contract="2031-01-01"))), "serial and contract date do not both agree with the created row"),
    ("the contract date agrees, the serial does not", dict(later=(OLD, dict(NEW, serial="SN8"))), "serial and contract date do not both agree with the created row"),
    ("the retired truck is still active", dict(later=(dict(OLD, status="active"), NEW)), "the retired truck is still active"),
    ("the retired truck was itself extended", dict(later=(dict(OLD, expiry="2032-08-20"), NEW)), "the retired truck was itself extended"),
    ("the device is also on another active row", dict(later=(OLD, NEW, make_row(org="ORG C (3)", unit="U3", vin="VIN3"))), "the device is also on another active row"),
    ("the created unit number is on two rows", dict(later=(OLD, NEW, dict(NEW, vin="VIN8"))), "the created unit number is not on exactly one other later row"),
    ("the unit was retired by exchange on two days", dict(groups=[GROUP, dict(GROUP, day="2031-08-15")]), "the unit was retired by exchange on more than one day"),
]


@pytest.mark.parametrize("name,changes,reason", NOT_PROVEN, ids=[c[0] for c in NOT_PROVEN])
def test_nothing_is_guessed(name, changes, reason):
    for policy in ("hold", "continue when proven"):
        got = run(policy, **changes)
        assert (got["outcome"], got["exchange"]) == (HELD, reason)


def test_an_exchange_the_snapshot_cannot_show_yet_changes_nothing():
    late = dict(GROUP, day="2031-09-25")                       # the later snapshot covers through 09-24
    got = run("continue when proven", groups=[late])
    assert (got["outcome"], got["exchange"], got["snapshot_only"]) == ("not renewed", None, "not renewed")
    assert touching(BASE, [late], BASE_LIST, LIST_DAY) == []


def test_an_exchange_the_base_snapshot_already_shows_changes_nothing():
    early = dict(GROUP, day="2031-08-01")                      # the base snapshot covers through 08-01
    assert touching(BASE, [early], BASE_LIST, LIST_DAY) == []


def test_an_exchange_of_another_organisation_or_unit_does_not_touch_the_row():
    assert touching(BASE, [dict(GROUP, org="ORG B")], BASE_LIST, LIST_DAY) == []
    assert touching(BASE, [dict(GROUP, out=["U2"])], BASE_LIST, LIST_DAY) == []


def test_an_immature_row_stays_immature_and_shows_what_was_seen():
    got = run("hold", list_day="2031-09-10")
    assert (got["outcome"], got["observed"]) == ("immature", HELD)


def test_an_unknown_policy_is_refused():
    with pytest.raises(ValueError):
        run("guess")


def test_continuation_returns_the_created_row():
    row, reason, evidence = continuation(BASE, GROUP, [OLD, NEW])
    assert row is NEW and reason.startswith("vehicle exchange on record")
