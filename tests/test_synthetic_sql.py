"""DuckDB is a test dependency only. The reference does not import model rows."""
from pathlib import Path

import pytest

duckdb = pytest.importorskip("duckdb")

from fsr.retention.annual import Scenario, annual, annual_paths
from fsr.retention.risk import risk_table
from fsr.retention.synthetic_terms import story


def test_daily_reference():
    query = (Path(__file__).parent / "sql" / "synthetic_risk.sql").read_text(encoding="ascii")
    with duckdb.connect(":memory:", config={"enable_external_access": "false"}) as db:
        rows = db.execute(query).fetchall()
    assert len(rows) == 40
    ledger = story()
    group = annual(ledger, 2035)
    for mode in Scenario:
        result = risk_table(annual_paths(ledger, 2035, mode), range(1, 11))
        expected = [r for r in rows if r[0] == mode.name]
        assert len(result) == len(expected) + 1 == 11
        for actual, row in zip(result[1:], expected):
            assert (actual.day, actual.at_risk, actual.organisations, actual.events) == row[1:5]
            assert actual.survival == pytest.approx(row[5], rel=0, abs=1e-12)
            assert (group.size, group.organisations, group.observed, group.gate.ordinary,
                    group.gate.proxies, group.coverage) == row[6:]
