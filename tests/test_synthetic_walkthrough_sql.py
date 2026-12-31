"""Audit the synthetic walkthrough from its roster and readings, before aggregation."""
from pathlib import Path

import pytest

from fsr.renewal.disclosure import bands
from fsr.renewal.summary import Decision, summarise
from fsr.renewal.synthetic_report import walkthrough

duckdb = pytest.importorskip("duckdb")


def test_walkthrough_reference():
    roster, cuts = walkthrough()
    assert set(cuts) == {"common", "individual", "conditional"}
    query = (Path(__file__).parent / "sql" / "synthetic_walkthrough.sql").read_text(encoding="ascii")
    with duckdb.connect(":memory:", config={"enable_external_access": "false"}) as db:
        db.execute("CREATE TABLE roster(sid VARCHAR PRIMARY KEY, org VARCHAR, roster_day DATE, expiry DATE)")
        db.execute("CREATE TABLE readings(policy VARCHAR, sid VARCHAR, org VARCHAR, outcome VARCHAR, "
                   "PRIMARY KEY (policy, sid))")
        db.executemany("INSERT INTO roster VALUES (?, ?, ?, ?)",
                       [(m.key, m.org, roster.day, m.expiry) for m in roster.members])
        db.executemany("INSERT INTO readings VALUES (?, ?, ?, ?)",
                       [(r.mode, r.key, r.org, r.outcome) for mode in cuts for r in cuts[mode]])
        groups = db.execute(query).fetchall()
        assert len(roster.members) == 48
        assert all(len(rows) == 48 and all(r.mode == policy for r in rows) for policy, rows in cuts.items())
        assert db.execute("SELECT * FROM expected EXCEPT ALL "
                          "SELECT policy, sid, org, gap, outcome FROM terms").fetchall() == []
        assert db.execute("SELECT policy, sid, org, gap, outcome FROM terms EXCEPT ALL "
                          "SELECT * FROM expected").fetchall() == []
        firms = db.execute("SELECT policy, org, joint FROM firms").fetchall()
        switches = db.execute("""
            SELECT b.policy, b.sid FROM terms a JOIN terms b USING (sid)
            WHERE a.policy = 'common' AND a.outcome <> b.outcome
        """).fetchall()
    # Common and individual have identical totals but different members.
    assert set(switches) == {(policy, f"{firm}{i}") for i in range(1, 7) for policy, firm in
                            [("individual", "A"), ("individual", "F"), ("conditional", "A")]}
    decisions = {p: tuple(Decision(r.key, r.org, r.outcome, r.reason, r.flags) for r in rows)
                 for p, rows in cuts.items()}
    for policy, rows in decisions.items():
        assert summarise(rows).firms == {org: state for p, org, state in firms if p == policy}

    subsets = {b.label: b.keys for factor in ("days", "size") for b in bands(roster.members, factor)}
    subsets["all"] = {m.key for m in roster.members}
    subsets.update({f"block {i}": {m.key for m in roster.members if m.key[1] == str(i)} for i in range(1, 7)})
    assert len(groups) == 36
    assert {(p, b) for p, b, *_ in groups} == {(p, b) for p in cuts for b in subsets}
    for policy, band, ids, *counts in groups:
        assert ids == sorted(subsets[band])
        report = summarise(decisions[policy], keys=subsets[band])
        subs, orgs = report.subscriptions, report.organisations
        assert counts == [
            subs.total, subs.known, subs.counts["renewed"], subs.bounds["renewed"].upper.count,
            orgs.total, orgs.known, orgs.counts["all renewed"], orgs.counts["none renewed"],
            orgs.counts["partly renewed"], orgs.bounds["all renewed"].upper.count,
        ], (policy, band)
        if band.startswith("block ") or band == "all":
            block = ([8, 7, 5, 6, 6, 5, 3, 1, 1, 4] if policy == "conditional"
                     else [8, 6, 4, 6, 6, 4, 2, 1, 1, 4])
            assert counts == [n * (6 if band == "all" else 1) for n in block]


def test_company_priority_also_applies_to_mixed_holds():
    query = (Path(__file__).parent / "sql" / "synthetic_walkthrough.sql").read_text(encoding="ascii")
    with duckdb.connect(":memory:", config={"enable_external_access": "false"}) as db:
        db.execute("CREATE TABLE roster(sid VARCHAR, org VARCHAR, roster_day DATE, expiry DATE)")
        db.execute("CREATE TABLE readings(policy VARCHAR, sid VARCHAR, org VARCHAR, outcome VARCHAR)")
        for sid, org, status in [("M1", "M", "not renewed"), ("M2", "M", "pending"),
                                 ("P1", "P", "extended"), ("P2", "P", "immature"),
                                 ("Q1", "Q", "renewed"), ("Q2", "Q", "immature")]:
            db.execute("INSERT INTO roster VALUES (?, ?, DATE '2035-06-28', DATE '2035-07-16')", [sid, org])
            db.execute("INSERT INTO readings VALUES ('common', ?, ?, ?)", [sid, org, status])
        db.execute(query)
        assert db.execute("SELECT org, joint, possible FROM firms ORDER BY org").fetchall() == [
            ("M", "undecided", False), ("P", "undecided", True), ("Q", "immature", True)]


def test_walkthrough_sql_band_edges_and_immature_denominators():
    """An immature term contributes to possible renewals but to neither known denominator."""
    query = (Path(__file__).parent / "sql" / "synthetic_walkthrough.sql").read_text(encoding="ascii")
    rows = [("X1a", "X", 12, "renewed"), ("X1b", "X", 13, "not renewed"),
            ("X1c", "X", 22, "renewed"), ("Y1", "Y", 23, "immature")]
    with duckdb.connect(":memory:", config={"enable_external_access": "false"}) as db:
        db.execute("CREATE TABLE roster(sid VARCHAR, org VARCHAR, roster_day DATE, expiry DATE)")
        db.execute("CREATE TABLE readings(policy VARCHAR, sid VARCHAR, org VARCHAR, outcome VARCHAR)")
        for sid, org, gap, outcome in rows:
            db.execute("INSERT INTO roster SELECT ?, ?, d, d + ?::INTEGER "
                       "FROM (VALUES (DATE '2048-04-28')) day_zero(d)", [sid, org, gap])
            db.execute("INSERT INTO readings VALUES ('individual', ?, ?, ?)", [sid, org, outcome])
        groups = db.execute(query).fetchall()

    # Firm X has three terms and is partly renewed, even in the first band.
    by_band = {band: ids for policy, band, ids, *_ in groups}
    assert set(by_band) == {"all", "block 1", "3-12 days", "13-22 days", "23-33 days",
                            "1 subscription", "2+ subscriptions"}
    assert by_band["3-12 days"] == ["X1a"]
    assert by_band["13-22 days"] == ["X1b", "X1c"]
    assert by_band["23-33 days"] == ["Y1"]
    assert by_band["1 subscription"] == ["Y1"]
    assert by_band["2+ subscriptions"] == ["X1a", "X1b", "X1c"]
    counts = {band: values for policy, band, ids, *values in groups}
    # Terms: total, known, renewed, possible. Firms: total, known, all, none, mixed, possible.
    assert counts["all"] == [4, 3, 2, 3, 2, 1, 0, 0, 1, 1]
    assert counts["3-12 days"] == [1, 1, 1, 1, 1, 1, 0, 0, 1, 0]
    assert counts["23-33 days"] == [1, 0, 0, 1, 1, 0, 0, 0, 0, 1]
