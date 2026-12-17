"""Shared synthetic rows. Nothing here comes from a vehicle, a driver or a company."""
import pytest


def make_row(**changes):
    row = dict(org="ORG A", unit="U1", vin="VIN1", serial="SN1", status="active", expiry="2031-08-20", returned=None)
    row.update(changes)
    return row


@pytest.fixture
def base():
    return make_row()


#: A snapshot taken on this day covers the state through 2031-09-24; the base row matures on 2031-09-19.
LIST_DAY = "2031-09-25"
