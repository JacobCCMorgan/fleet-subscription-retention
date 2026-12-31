"""Fictional roster, hand totals and the actual files a reader can rebuild."""
from collections import Counter
from pathlib import Path
import sys
from xml.etree import ElementTree as ET

import pytest

from fsr.renewal.review import decisions, worklist
from fsr.renewal.summary import summarise
from fsr.renewal.synthetic_report import assets, main, walkthrough


def test_every_role_has_the_expected_evidence():
    roster, cuts = walkthrough()
    assert len(roster.members) == 48
    assert len(roster.trace) == 48 and not roster.excluded
    for member in roster.members:
        assert member.years == 1
        assert member.serial == "S" + member.key
        assert member.vin == "V" + member.key
        assert member.unit == "U" + member.key
        assert member.org == "GROUP " + member.key[:2]
        assert member.days == {"A": 3, "B": 18, "C": 33, "Da": 3, "Db": 33,
                               "Ea": 18, "Eb": 33, "F": 3}[member.key[0] + member.key[2:]]
    for mode, rows in cuts.items():
        view = summarise(decisions(rows))
        extra = 6 if mode == "conditional" else 0
        assert view.subscriptions.counts == {"renewed": 24+extra, "not renewed": 12,
                                            "pending": 12-extra, "immature": 0}
        assert view.organisations.counts == {"all renewed": 12+extra, "none renewed": 6,
                                            "partly renewed": 6, "undecided": 12-extra, "immature": 0}
        assert [r.key for r in rows] == [m.key for m in roster.members]
        for r, m in zip(rows, roster.members):
            short = mode == "individual" and m.days == 3
            assert r.snapshot == ("2035-08-01" if short else "2035-08-31")
            assert r.through == ("2035-07-31" if short else "2035-08-30")
            assert r.match == "organisation + VIN" and r.org == m.org
            expected = {"A": "pending: unpaid" if mode == "common" else "renewed", "B": "extended",
                        "C": "not renewed: deleted", "Db": "not renewed: old device closed",
                        "F": "pending: expired but still active" if short else "renewed"}
            role = m.key[0] + m.key[2:]
            assert r.reason == expected.get(role, "renewed")
            assert r.flags == (("device changed",) if role == "F" and not short else
                               ("old device closed",) if role == "Db" else ())
            reverse = role == "A" and mode == "conditional"
            assert r.boundary_check == ("reversed to day start" if reverse else "unchanged")
    assert Counter(x.review for x in worklist(cuts["common"])) == {
        "Check billing status": 6, "Recheck the short extension": 6,
        "Verify closure evidence": 6, "Check device replacement": 6}


def test_rebuild_text_and_accessible_figure():
    result = assets()
    target = Path(__file__).resolve().parents[1] / "examples" / "renewal"
    assert set(result) == {p.name for p in target.glob("synthetic_*")}
    for name, text in result.items():
        assert (target / name).read_bytes() == text.encode("ascii")
    md = result["synthetic_review.md"]
    assert "| Individual | renewed | pending | 6 |" in md
    assert "| Common | Terms | 24/48 (50.0%) [36.4%, 63.6%]" in md
    assert "| 24/36 (66.7%) [50.3%, 79.8%] | 50.0% to 75.0% |" in md
    assert "The total is withheld" in md
    svg = ET.fromstring(result["synthetic_bands.svg"])
    assert svg.attrib["aria-labelledby"] == "heading summary"
    assert {e.attrib.get("id") for e in svg if "id" in e.attrib} == {"heading", "summary"}
    bars = [float(r.attrib["width"]) for r in svg.findall(".//{*}rect")][2::2]
    assert bars == [246.67, 185, 123.33]
    for value in ("12/18 (66.7%)", "6/12 (50.0%)", "6/18 (33.3%)"):
        assert value in result["synthetic_bands.svg"] and value in md


def test_command_and_no_overwrites(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(sys, "argv", ["synthetic"])
    main()
    files = assets()
    assert capsys.readouterr().out == files["synthetic_review.md"]
    destination = tmp_path / "new"
    monkeypatch.setattr(sys, "argv", ["synthetic", "--write", str(destination)])
    main()
    assert {p.name: p.read_bytes() for p in destination.iterdir()} == {
        n: t.encode("ascii") for n, t in files.items()}
    with pytest.raises(FileExistsError):
        main()


def test_synthetic_evidence_is_only_used_in_its_declared_role(monkeypatch):
    from fsr.renewal import synthetic_report as report

    build, compare = report.build_roster, report.compare
    used = []

    def verify(day, month, inputs, *, truncated):
        assert len(inputs) == 49 and len(truncated) == 48
        assert inputs[0]["snapshot"].isoformat() == "2035-07-02"
        assert inputs[0]["contract"] == "2030-01-01"
        assert inputs[0]["key"] == "A1"
        assert list(reversed(truncated)) == inputs[1:]
        assert all(r["snapshot"] == day and r["contract"].value == "2033-07-01" for r in truncated)
        assert {r["contract"].available for r in truncated} == {day}
        used.append("roster")
        return build(day, month, inputs, truncated=truncated)

    def views(roster, snapshots, *, conditional):
        assert len(conditional.traces) == 6
        assert {t.next_start for t in conditional.traces.values()} == {"unpaid"}
        assert all(len(rows) == 48 for rows in snapshots.values())
        for r in snapshots["2035-08-31"]:
            if r["vin"].startswith("VB"):
                assert r["expiry"] == "2035-08-16"
            if r["vin"].startswith("VF"):
                assert r["serial"] == "NEW" + r["vin"][1:]
        used.append("comparison")
        return compare(roster, snapshots, conditional=conditional)

    monkeypatch.setattr(report, "build_roster", verify)
    monkeypatch.setattr(report, "compare", views)
    report.walkthrough()
    assert used == ["roster", "comparison"]


def test_module_entry_point_and_help(monkeypatch, capsys):
    from runpy import run_module

    monkeypatch.delitem(sys.modules, "fsr.renewal.synthetic_report")
    monkeypatch.setattr(sys, "argv", ["synthetic", "--help"])
    with pytest.raises(SystemExit) as stop:
        run_module("fsr.renewal.synthetic_report", run_name="__main__")
    assert stop.value.code == 0
    assert "fictional expiry review" in capsys.readouterr().out


def test_report_distinguishes_counts_and_applies_the_joint_display(monkeypatch):
    from fsr.renewal import synthetic_report as report
    from fsr.renewal.review import Task

    tasks = (Task("A", "delayed", "review"), Task("B", "delayed", "review"), Task("C", "hold", "check"))
    monkeypatch.setattr(report, "worklist", lambda common: tasks)
    protect = report.protect
    called = []

    def checked(atoms, groups, rates):
        assert atoms == {"left": 4, "right": 4, "other": 12}
        assert groups == {"pair": ("left", "right"), "all": ("left", "right", "other")}
        assert rates == {"fraction": ("other", "all")}
        result = protect(atoms, groups, rates)
        assert result.rates["fraction"] is None
        called.append(True)
        return result

    monkeypatch.setattr(report, "protect", checked)
    md = report.assets()["synthetic_review.md"]
    assert called == [True]
    assert "| delayed | review | 2 |" in md and "| hold | check | 1 |" in md


def test_report_order_is_independent_of_the_order_changes_were_discovered(monkeypatch):
    from fsr.renewal import synthetic_report as report

    original = report._changes
    reference = report.assets()
    monkeypatch.setattr(report, "_changes",
                        lambda cuts, mode: dict(reversed(list(original(cuts, mode).items()))))
    assert report.assets() == reference


def test_bands_and_figure_use_the_common_snapshot_when_movements_do_not_cancel(monkeypatch):
    from fsr.renewal import synthetic_report as report

    build, compare = report.build_roster, report.compare

    def postpone(row, key):
        return dict(row, expiry="2035-07-16") if key.startswith("F") else row

    def shift_due_date(day, month, inputs, *, truncated):
        return build(day, month, [postpone(r, r["key"]) for r in inputs],
                     truncated=[postpone(r, r["key"]) for r in truncated])

    def with_midmonth_observations(roster, snapshots, *, conditional):
        early = [postpone(r, r["vin"][1:]) for r in snapshots[report.EARLY]]
        late = [dict(r, expiry="2036-07-16") if r["vin"].startswith("VF") else r
                for r in snapshots[report.COMMON]]
        middle = [a if a["vin"].startswith("VF") else b for a, b in zip(early, late)]
        dates = {report.EARLY: early, "2035-08-16": middle, report.COMMON: late}
        cuts = compare(roster, dates, conditional=conditional)
        for mode, target in (("common", "renewed"), ("individual", "pending")):
            assert [r.outcome for r in cuts[mode] if r.key.startswith("F")] == [target] * 6
        return cuts

    monkeypatch.setattr(report, "build_roster", shift_due_date)
    monkeypatch.setattr(report, "compare", with_midmonth_observations)
    files = report.assets()
    for label, share in (("3-12 days", "6/12 (50.0%)"), ("13-22 days", "12/18 (66.7%)")):
        assert f"| days | {label} | {share}" in files["synthetic_review.md"]
    chart = ET.fromstring(files["synthetic_bands.svg"])
    labels = [t.text for t in chart.findall(".//{*}text") if t.text[0].isdigit() and "/" in t.text]
    assert labels == ["6/12 (50.0%)", "12/18 (66.7%)", "6/18 (33.3%)"]


def test_reason_only_changes_do_not_add_movements(monkeypatch):
    from dataclasses import replace
    from fsr.renewal import synthetic_report as report

    roster, cuts = walkthrough()
    earlier = cuts["individual"]
    assert sum(r.reason == "not renewed: deleted" for r in earlier) == 6
    changed = tuple(replace(r, reason="not renewed: returned")
                    if r.reason == "not renewed: deleted" else r for r in earlier)
    monkeypatch.setattr(report, "walkthrough", lambda: (roster, dict(cuts, individual=changed)))
    section = assets()["synthetic_review.md"].split("## Which terms move?")[1].split("##")[0]
    assert [s for s in section.splitlines() if s.startswith("| Individual")] == [
        "| Individual | pending | renewed | 6 |",
        "| Individual | renewed | pending | 6 |",
    ]


def test_overview_distinguishes_confirmed_terms_from_the_review_queue():
    roster, cuts = walkthrough()
    readings = cuts["common"]
    tasks = {t.key for t in worklist(readings)}
    renewed = {r.key for r in readings if r.outcome == "renewed"}
    assert not (renewed & tasks)
    assert tasks | renewed == {m.key for m in roster.members}
    losses = sum(r.outcome == "not renewed" for r in readings)
    moved = sum(a.outcome != b.outcome for a, b in zip(readings, cuts["individual"]))
    overview = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="ascii")
    intro = " ".join(overview.split("## The same renewal rate")[1].split("## ")[0].split())
    assert f"both count **{len(renewed)} of {len(readings)} terms as renewed**" in intro
    assert f"They disagree on **{moved} terms**" in intro
    assert f"**{len(tasks)} terms for review**" in intro
    assert f"{losses} did not renew and {len(tasks)-losses} remain unresolved" in intro
