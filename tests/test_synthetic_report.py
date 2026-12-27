"""Require exact reproduction from both supported interpreters."""
from pathlib import Path
import xml.etree.ElementTree as ET

import pytest

pytest.importorskip("numpy")

from fsr.retention.synthetic_report import assets


def test_synthetic_walkthrough():
    result = assets()
    root = Path(__file__).resolve().parents[1] / "examples" / "synthetic"
    assert set(result) == {p.name for p in root.glob("synthetic_*")}
    for name, content in result.items():
        assert content.encode("ascii") == (root / name).read_bytes()
        if name.endswith(".svg"):
            assert ET.fromstring(content).tag.endswith("}svg")
    text = result["synthetic_report.md"]
    assert "| Qualified proxies | 10 | 3 | 0.675000 | 0.388889 to 1.000000 | 2000 | 0 |" in text
    assert "| Independent evidence | 10 | 2 | 0.771429 | 0.500000 to 1.000000 |" in text
    assert text.count("0.590625 | 0.311688 to 0.888889") == 2


def test_report_requires_interval_support(monkeypatch):
    from fsr.retention import synthetic_report as report
    from fsr.retention.bootstrap import Interval

    missing = Interval(None, None, 0, (), "unknown organisation")
    monkeypatch.setattr(report, "intervals", lambda paths, *args, **kwargs:
                        {name: {10: missing} for name in paths})
    with pytest.raises(ValueError, match="lost endpoint support"):
        report.assets()


def test_command_prints_or_writes_to_a_new_directory(monkeypatch, tmp_path, capsys):
    import sys
    from fsr.retention import synthetic_report as report

    files = {"synthetic_report.md": "Example\n", "synthetic_risk.svg": "<svg/>"}
    monkeypatch.setattr(report, "assets", lambda: files)
    monkeypatch.setattr(sys, "argv", ["walkthrough"])
    report.main()
    assert capsys.readouterr().out == files["synthetic_report.md"]

    destination = tmp_path / "new"
    monkeypatch.setattr(sys, "argv", ["walkthrough", "--write", str(destination)])
    report.main()
    assert capsys.readouterr().out == ""
    assert {p.name: p.read_bytes() for p in destination.iterdir()} == {
        name: text.encode("ascii") for name, text in files.items()
    }
    with pytest.raises(FileExistsError):
        report.main()


def test_subscription_keys_match_the_walkthrough():
    from fsr.retention.synthetic_terms import story

    firms = "cyan indigo plum lime teal gold mint coral navy cyan".split()
    assert [(t.key, t.org) for t in story().terms] == list(zip("abcdefghij", firms))


def test_each_scenario_needs_support_and_zero_is_a_valid_estimate(monkeypatch):
    from dataclasses import replace
    from fsr.retention import synthetic_report as report
    from fsr.retention.bootstrap import Interval

    original = report.annual
    zero = Interval(0.0, 0.0, 2000, (), None)
    values = {m.name: {10: zero} for m in report.Scenario}
    monkeypatch.setattr(report, "intervals", lambda *args, **kwargs: values)

    def annual_at_limit(ledger, year, mode):
        return replace(original(ledger, year, mode), retention=estimate)

    monkeypatch.setattr(report, "annual", annual_at_limit)
    estimate = 0.0
    assert "0.000000 to 0.000000" in report.assets()["synthetic_report.md"]
    estimate = None
    with pytest.raises(ValueError, match="lost endpoint support"):
        report.assets()
    estimate = 0.0
    values["LATE"][10] = Interval(None, None, 0, (), "unknown organisation")
    with pytest.raises(ValueError, match="lost endpoint support"):
        report.assets()


def test_report_module_help_describes_the_example(monkeypatch, capsys):
    import runpy
    import sys

    module = "fsr.retention.synthetic_report"
    monkeypatch.delitem(sys.modules, module, raising=False)
    monkeypatch.setattr(sys, "argv", [module, "--help"])
    with pytest.raises(SystemExit) as exit_info:
        runpy.run_module(module, run_name="__main__")
    assert exit_info.value.code == 0
    help_text = " ".join(capsys.readouterr().out.split())
    assert "--write" in help_text and "fictional ten-day walkthrough" in help_text
