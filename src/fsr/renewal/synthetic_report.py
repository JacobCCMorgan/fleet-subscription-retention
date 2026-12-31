"""Rebuild the fictional expiry review without network access or optional packages."""
from argparse import ArgumentParser
from collections import Counter
from datetime import date
from pathlib import Path

from .cutoffs import DayEnd, Trace, compare
from .disclosure import protect, stratify
from .review import decisions, worklist
from .roster import Field, build_roster
from .summary import summarise

EARLY = "2035-08-01"
COMMON = "2035-08-31"
LABEL = {"common": "Common", "individual": "Individual", "conditional": "Assumed day end"}


def walkthrough():
    """Six copies of a six-firm story. No source files or external keys."""
    day = date(2035, 6, 28)
    inputs, early, late, edits = [], [], [], {}
    for block in range(1, 7):
        for role, due in (("A", 1), ("B", 16), ("C", 31), ("Da", 1),
                          ("Db", 31), ("Ea", 16), ("Eb", 31), ("F", 1)):
            company = role[0] + str(block)
            key = company + role[1:]
            end = f"2035-07-{due:02d}"
            row = dict(org="GROUP " + company, vin="V" + key, unit="U" + key, serial="S" + key,
                       expiry=end, current_generation=True, status="active")
            inputs.append(dict(row, key=key, snapshot=day,
                               contract=Field("2033-07-01", "roster.contract", day)))
            later = dict(row, returned=None, expiry=f"2036-07-{due:02d}")
            if role == "A":
                later["status"] = "unpaid"
                edits[key] = Trace((("active", "unpaid"),), unique=True, next_start="unpaid")
            elif role == "B":
                later["expiry"] = "2035-08-16"
            elif role == "C":
                later.update(status="deleted", expiry=end)
            elif role == "Db":
                later.update(status="inactive", expiry=end, current_generation=False)
            elif role == "F":
                later["serial"] = "NEW" + key
            late.append(later)
            early.append(dict(later, status="active") if role in ("A", "Da") else dict(row, returned=None))
    # A later re-extract must not replace a feature, even for the same key.
    future = dict(inputs[0], snapshot=date(2035, 7, 2), contract="2030-01-01")
    roster = build_roster(day, "2035-07", [future, *inputs], truncated=list(reversed(inputs)))
    cuts = compare(roster, {COMMON: late, EARLY: early}, conditional=DayEnd(COMMON, edits))
    return roster, cuts


def _changes(cuts, mode):
    return Counter((left.outcome, right.outcome)
                   for left, right in zip(cuts["common"], cuts[mode])
                   if left.outcome != right.outcome)


def _chart(groups):
    lines = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 760 284" role="img" '
        'aria-labelledby="heading summary">',
        '<title id="heading">Confirmed renewals by time to expiry</title>',
        '<desc id="summary">Synthetic common-cutoff counts. Each bar uses all terms in its band.</desc>',
        '<rect width="760" height="284" fill="#f4f7fa" rx="14"/>',
        '<g font-family="Arial, sans-serif" fill="#163553">',
        '<text x="28" y="36" font-size="15" font-weight="bold">SYNTHETIC   /   COMMON CUTOFF</text>',
        '<text x="28" y="72" font-size="25" font-weight="bold">Confirmed share by time to expiry</text>',
    ]
    for i, (band, stats) in enumerate(groups):
        cell = stats.subscriptions.all_rates["renewed"]
        y = 98 + 45 * i
        lines.extend([
            f'<text x="28" y="{y+19}" font-size="18">{band.label}</text>',
            f'<rect x="174" y="{y}" width="370" height="23" rx="4" fill="#d6e0eb"/>',
            f'<rect x="174" y="{y}" width="{370 * cell.value:.2f}" height="23" rx="4" fill="#006d68"/>',
            f'<text x="560" y="{y+19}" font-size="18">{cell.count}/{cell.denominator} '
            f'({cell.value:.1%})</text>',
        ])
    lines.append('<text x="28" y="259" font-size="16">All terms in each band, including pending cases.</text>')
    return "\n".join([*lines, "</g>", "</svg>", ""])


def _format(cell):
    return (f"{cell.count}/{cell.denominator} ({cell.value:.1%})"
            f" [{cell.lower:.1%}, {cell.upper:.1%}]")


def _report(cuts, rows, strata):
    out = [
        "# Synthetic renewal review", "",
        "Every firm, term and status edit is fictional. Six copies of the same six-company story",
        "demonstrate the accounting. Intervals illustrate calculation only.", "",
        "The June 28 roster covers July 2035 expiries. The August 31 list covers",
        "August 30. On August 1 only the earliest expiry group has matured.", "",
        "## Same group, different readings", "",
        "Only the common cutoff feeds review. The individual view reads some terms earlier.",
        "The last view assumes an end-of-day export and reverses eligible edits to day start.",
        "It does not establish when the export took place.", "",
        "Brackets show cellwise 95% Wilson limits. The range in the last column resolves every",
        "open case against or for renewal, keeping the full denominator. A known nonrenewal",
        "prevents a firm from reaching full renewal. Shared firms can narrow term intervals.", "",
        "| Reading | Unit | Confirmed / all | Confirmed / known | Scenario range |",
        "| --- | --- | --- | --- | --- |",
    ]
    for mode, cohort in rows.items():
        result = summarise(cohort)
        for label, table, target in (("Terms", result.subscriptions, "renewed"),
                                     ("Firms", result.organisations, "all renewed")):
            limits = table.bounds[target]
            out.append(f"| {LABEL[mode]} | {label} | {_format(table.all_rates[target])} | "
                       f"{_format(table.known_rates[target])} | "
                       f"{limits.lower.value:.1%} to {limits.upper.value:.1%} |")
    stats = summarise(rows["common"])
    out += ["", "A firm counts as confirmed only if every term renewed. Mixed firms are known.",
            "Common-cutoff firms by outcome", ""]
    for name in ("all renewed", "none renewed", "partly renewed", "undecided"):
        out.append(f"- {name.capitalize()} - {stats.organisations.counts[name]}")
    out += ["", "## Which terms move?", "", "| Alternative | Common outcome | Alternative outcome | Terms |",
            "| --- | --- | --- | --- |"]
    for mode in ("individual", "conditional"):
        for (left, right), n in sorted(_changes(cuts, mode).items()):
            out.append(f"| {LABEL[mode]} | {left} | {right} | {n} |")
    out += ["", "Individual scoring counts an early extension of a full year that later shows unpaid.",
            "It also misses later renewals of initially expired active terms. The two changes",
            "cancel in the headline count. They concern different subscriptions.", "",
            "## Common-cutoff review", "", "| Evidence | Suggested check | Terms |", "| --- | --- | --- |"]
    checks = Counter((t.reason, t.review) for t in worklist(cuts["common"]))
    for (reason, check), n in sorted(checks.items()):
        out.append(f"| {reason} | {check} | {n} |")
    out += ["", "These checks imply neither collection nor successful contact.", "",
            "## Stratification", "", "![Confirmed shares](synthetic_bands.svg)", "",
            "| Factor | Band | Confirmed terms / all | Fully renewed firms / represented |",
            "| --- | --- | --- | --- |"]
    for factor, parts in strata.items():
        for band, result in parts:
            out.append(f"| {factor} | {band.label} | {_format(result.subscriptions.all_rates['renewed'])} | "
                       f"{_format(result.organisations.all_rates['all renewed'])} |")
    out += ["", "Firms use their whole July outcome and can appear in several rows.",
            "Tenure falls back to the whole group because the unknown band is empty.", "",
            "## Disclosure rehearsal", "",
            "The tables above are exact fictional fixtures for testing. They are not a release template.",
            "In a separate fictional panel two small cells could be recovered from their sum."]
    display = protect({"left": 4, "right": 4, "other": 12},
                      {"pair": ("left", "right"), "all": ("left", "right", "other")},
                      {"fraction": ("other", "all")})
    out += [f"Both cells show `{display.counts['left']}`. Their sum is {display.counts['pair']}.",
            f"The total is {display.counts['all']}. The share and its interval are omitted.",
            "", "This is a method demonstration. It estimates no intervention effect or future churn.", ""]
    return "\n".join(out)


def assets():
    roster, cuts = walkthrough()
    rows = {mode: decisions(view) for mode, view in cuts.items()}
    strata = {factor: stratify(roster.members, rows["common"], factor)
              for factor in ("size", "days", "tenure")}
    return {"synthetic_review.md": _report(cuts, rows, strata),
            "synthetic_bands.svg": _chart(strata["days"])}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--write", type=Path, help="create a new directory for both files")
    destination = parser.parse_args().write
    data = assets()
    if destination is None:
        print(data["synthetic_review.md"], end="")
        return
    destination.mkdir()
    for name, text in data.items():
        (destination / name).write_bytes(text.encode("ascii"))


if __name__ == "__main__":
    main()
