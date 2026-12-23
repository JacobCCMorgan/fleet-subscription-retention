"""The alternative policy holds whenever the retired row contradicts a clean hand-over."""
import pytest

from conftest import make_row
from fsr.exchange import HELD, classify_with_exchanges

BASE_LIST, LIST_DAY = "2031-08-02", "2031-09-25"
BASE = make_row(org="ORG A (1)", contract="2029-08-20")
GROUP = {"day": "2031-08-10", "org": "ORG A", "out": ["U1"], "in": ["U9"]}
OLD = make_row(org="ORG A (1)", contract="2029-08-20", status="deleted", serial="")
NEW = make_row(org="ORG A (1)", contract="2029-08-20", unit="U9", vin="VIN9", expiry="2032-08-20")


def continued(old):
    return classify_with_exchanges(BASE, [old, NEW], LIST_DAY, [GROUP], BASE_LIST, "continue when proven")


@pytest.mark.parametrize("name, change, reason", [
    ("extended by a day", dict(expiry="2031-08-21"), "the expiry of the retired truck was changed"),
    ("extended by two months", dict(expiry="2031-10-20"), "the expiry of the retired truck was changed"),
    ("moved to an earlier day", dict(expiry="2031-08-10"), "the expiry of the retired truck was changed"),
    ("extended by a term", dict(expiry="2032-08-20"), "the retired truck was itself extended"),
    ("expiry not known", dict(expiry=None), "the expiry of the retired truck is not known"),
], ids=lambda v: v if isinstance(v, str) and " " in v and "truck" not in v else "")
def test_a_changed_or_unknown_expiry_on_the_retired_row_keeps_the_hold(name, change, reason):
    got = continued(dict(OLD, **change))
    assert got["outcome"] == HELD and got["exchange"] == reason
    assert "identity continued to the created unit" not in got["flags"]


def test_an_untouched_retired_row_still_continues():
    assert continued(OLD)["outcome"] == "renewed"
