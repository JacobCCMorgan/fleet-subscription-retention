"""Check every key, support count, denominator, share and interval against DuckDB."""
from dataclasses import replace
from pathlib import Path

import pytest

from fsr.renewal.summary import summarise
from test_synthetic_summary import cohort

duckdb = pytest.importorskip("duckdb")


def flatten(report):
    for unit, table in (("organisation", report.organisations), ("subscription", report.subscriptions)):
        for label, cell in table.all_rates.items():
            yield (unit, label, "", "all"), cell, None
        for label, cell in table.known_rates.items():
            yield (unit, label, "", "known"), cell, None
        for label, limits in table.bounds.items():
            yield (unit, label, "", "minimum"), limits.lower, None
            yield (unit, label, "", "maximum"), limits.upper, None
    for (label, reason), detail in report.reason_rates.items():
        yield ("subscription", label, reason, "overall"), detail.overall, detail.organisations
        yield ("subscription", label, reason, "within"), detail.within, detail.organisations


def check(reference, band, report):
    expected = {r[1:5]: r[5:] for r in reference if r[0] == band}
    assert len(expected) == 32
    for key, cell, support in flatten(report):
        assert key in expected
        count, base, firms, share, low, high = expected.pop(key)
        assert (cell.count, cell.denominator, support) == (count, base, firms), key
        for value, target in [(cell.value, share), (getattr(cell, "lower", None), low),
                              (getattr(cell, "upper", None), high)]:
            if target is None:
                assert value is None, key
            else:
                assert value == pytest.approx(target, rel=0, abs=1e-12), key
    assert not expected


def test_renewal_reference():
    query = (Path(__file__).parent / "sql" / "synthetic_renewal.sql").read_text(encoding="ascii")
    with duckdb.connect(":memory:", config={"enable_external_access": "false"}) as db:
        reference = db.execute(query).fetchall()
    assert len(reference) == 96
    month = summarise(cohort())
    check(reference, "month", month)
    check(reference, "focus", summarise(cohort(), keys={"A1", "C1", "D2", "E1", "F1", "G2"}))
    check(reference, "empty", summarise(cohort(), keys=set()))

    # Keep the displayed fraction intact and change only its denominator label.
    key = ("pending", "billing")
    original = month.reason_rates[key]
    altered = replace(original, within=replace(original.within, denominator=15))
    bad = replace(month, reason_rates={**month.reason_rates, key: altered})
    with pytest.raises(AssertionError):
        check(reference, "month", bad)

    # Keep all outcome counts fixed and move just one subscription between pending reasons.
    rows = tuple(replace(d, reason="billing") if d.key == "I1" else d for d in cohort())
    revised = summarise(rows)
    assert revised.subscriptions == month.subscriptions
    assert revised.organisations == month.organisations
    with pytest.raises(AssertionError):
        check(reference, "month", revised)
