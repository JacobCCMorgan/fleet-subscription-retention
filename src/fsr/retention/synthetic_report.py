"""Rebuild the fictional ten-day walkthrough as Markdown and static SVG."""
import argparse
from pathlib import Path

from .annual import Scenario, annual, annual_paths
from .bootstrap import intervals
from .risk import risk_table
from .synthetic_terms import story

LABELS = {
    Scenario.MAIN: "Qualified proxies",
    Scenario.INDEPENDENT: "Independent evidence",
    Scenario.EARLY: "Retirement at lower end",
    Scenario.LATE: "Retirement at upper end",
}
INK, GREEN, BLUE, AMBER = "#142b40", "#006956", "#2261a0", "#a04415"


def _text(x, y, value, size=16, color=INK, weight=400, anchor="start"):
    return (f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" '
            f'font-weight="{weight}" fill="{color}">{value}</text>')


def _frame(title, desc, height):
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 920 {height}" role="img">',
        f'<title>{title}</title>', f'<desc>{desc}</desc>',
        f'<rect width="920" height="{height}" rx="16" fill="#f5f8fb"/>',
        '<g font-family="Arial, sans-serif">',
        _text(32, 36, "SYNTHETIC   /   TEN DAYS", 15, GREEN, 700),
        _text(32, 74, title, 27, INK, 700),
    ]


def _timeline(days):
    svg = _frame("A gap removes exposure, not tenure",
                 "Term j leaves after day two and returns after day five.", 390)
    for y, label in enumerate(("Day", "Term j", "At risk", "Firms", "Exits", "Retained")):
        svg.append(_text(32, 122 + 43*y, label, 17, INK, 600))
    for r in days:
        x = 155 + 71*r.day
        on = any(s.covers(story().cutoff.replace(day=r.day)) for s in story().terms[-1].spans)
        shade = GREEN if on else "#e4eaf0"
        svg.append(f'<rect x="{x-32}" y="141" width="64" height="32" rx="5" fill="{shade}"/>')
        values = (r.day, "in" if on else "gap", r.at_risk, r.organisations,
                  r.events, f"{r.survival:.1%}")
        for i, value in enumerate(values):
            color = "#ffffff" if i == 1 and on else (AMBER if i == 4 and value else INK)
            svg.append(_text(x, 122 + i*43, value, 16, color, 600, "middle"))
    svg.append(_text(32, 371, "Exits include the day-four proxy. Day six is an administrative censor.", 15))
    return "\n".join(svg + ["</g></svg>", ""])


def _comparison(results):
    svg = _frame("What changes when the exit rule changes?",
                 "Day-ten retention and pointwise cluster percentile intervals.", 375)
    for tick in range(0, 101, 25):
        x = 280 + tick*5
        svg.extend([f'<path d="M{x} 119V310" stroke="#c8d5de"/>',
                    _text(x, 110, f"{tick}%", 15, INK, 400, "middle")])
    for i, (mode, result, ci) in enumerate(results):
        y = 146 + 48*i
        color = (GREEN, BLUE, AMBER, AMBER)[i]
        x, lo, hi = (round(280 + 500*v, 2) for v in (result.retention, ci.lower, ci.upper))
        svg += [_text(32, y+6, LABELS[mode], 17),
                f'<path d="M{lo} {y}H{hi}" stroke="{color}" stroke-width="4"/>',
                f'<path d="M{lo} {y-7}v14 M{hi} {y-7}v14" stroke="{color}" stroke-width="2"/>',
                f'<circle cx="{x}" cy="{y}" r="8" fill="{color}" stroke="white" stroke-width="2"/>',
                _text(886, y+6, f"{result.retention:.1%}", 18, color, 700, "end")]
    svg.append(_text(32, 350, "Dots show retention. Lines show 95% pointwise intervals from whole-firm resampling."))
    return "\n".join(svg + ["</g></svg>", ""])


def assets() -> dict[str, str]:
    """Render this fixed test case only. Never substitute operational records."""
    ledger = story()
    paths = {m.name: annual_paths(ledger, 2035, m) for m in Scenario}
    intervals_by_mode = intervals(paths, [10], seed=81)
    results = [(m, annual(ledger, 2035, m), intervals_by_mode[m.name][10]) for m in Scenario]
    days = risk_table(paths["MAIN"], range(1, 11))[1:]
    if any(r.retention is None or ci.lower is None for _, r, ci in results):
        raise ValueError("synthetic fixture lost endpoint support")
    main = results[0][1]
    lines = [
        "# Synthetic retention walkthrough", "",
        "All terms and firms are fictional. The window covers only the first ten days of 2035.",
        "This example demonstrates a method. It does not measure business performance.", "",
        f"The opening group has {main.size} subscriptions at {main.organisations} organisations.",
        f"Observed exits account for {main.observed}/{main.size} ({main.exit_share:.1%}).",
        "That is a documented minimum. Its complement ignores censoring and proxy exits.", "",
        f"The year screen has {main.gate.proxies}/{main.gate.ordinary} proxy exits and "
        f"{main.gate.unknown}/{main.gate.assigned} assignments without evidence.",
        f"Coverage is {main.coverage}/{main.size}, or {main.strict_coverage}/{main.size} "
        "when proxy endpoints do not count.", "",
        "## Daily risk sets", "",
        "| Day | Terms | Firms | Entries after day | Returns | Proxies | Gaps | Retired | Other censors | Retention |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in days:
        lines.append(f"| {r.day} | {r.at_risk} | {r.organisations} | {r.enter_after} | {r.returns} | "
                     f"{r.proxies} | {r.interrupted} | {r.retired} | {r.censored} | {r.survival:.4f} |")
    lines += [
        "", "Term j contributes on days one and two, then six through ten.",
        "The main product is (9/10) x (7/8) x (6/7). The first risk set includes two terms at one firm.",
        "", "## Day-ten sensitivity", "",
        "| Rule | Opening terms | Events | Retention | 95% interval | Valid draws | Failed draws |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for mode, r, ci in results:
        count = r.observed + r.proxies + r.assumed
        lines.append(f"| {LABELS[mode]} | {r.size} | {count} | {r.retention:.6f} | "
                     f"{ci.lower:.6f} to {ci.upper:.6f} | {ci.valid} | {sum(n for _, n in ci.failures)} |")
    lines += [
        "", "Without proxy evidence, term b is censored on day three. Check its closure evidence first.",
        "Both retirement assumptions agree because the example has an exact retirement day.",
        "Check replacement records before reading an administrative exit as a customer loss.", "",
        "The intervals use 2,000 paired organisation draws with PCG64 seed 81.",
        "Nine firms illustrate the mechanics only. Percentile coverage can be poor with few clusters.",
        "Scenario differences are not treatment effects, forecasts or bounds on true retention.", "",
    ]
    return {"synthetic_report.md": "\n".join(lines), "synthetic_risk.svg": _timeline(days),
            "synthetic_scenarios.svg": _comparison(results)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", type=Path, help="create a new directory for all three files")
    args = parser.parse_args()
    files = assets()
    if args.write is None:
        print(files["synthetic_report.md"], end="")
    else:
        args.write.mkdir()
        for name, value in files.items():
            (args.write / name).write_bytes(value.encode("ascii"))


if __name__ == "__main__":
    main()
