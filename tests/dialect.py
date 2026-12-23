"""An invented change-log wording for the tests. It imitates no real system."""
import re

from fsr.changelog import Dialect

DIALECT = Dialect(
    update=re.compile(r"^EDIT UNIT (?P<unit>\S+) \| (?P<changes>.*)$"),
    change=re.compile(r"\s*(?P<field>[^=;>]+?)\s*=(?P<old>[^>;]*)>(?P<new>[^;]*);?"),
    exchange_out=re.compile(r"^UNIT (?P<unit>\S+) RETIRED BY SWAP$"),
    exchange_in=re.compile(r"^UNIT (?P<unit>\S+) STARTED BY SWAP$"),
    transfer=re.compile(r"^MOVE (?P<direction>OUT|IN) UNIT (?P<unit>\S+) .*$"),
    old_device_closed=re.compile(r"^CLOSED OLD DEVICE (?P<serial>\S+)$"),
    skip=re.compile(r"secret", re.I),
    fields={"end_day": "expiry", "state": "status", "back_day": "returned", "device": "serial", "truck_id": "vin", "number": "unit"},
    ignored=("start_day",),
)


def log_row(day, description, org="ORG A", operator="op1"):
    return (operator, day, description, org)
