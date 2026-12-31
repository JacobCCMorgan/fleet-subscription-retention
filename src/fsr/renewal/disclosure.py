"""Cohort stratification and joint suppression for synthetic count tables."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Iterable, Mapping, Sequence

from .roster import Member
from .summary import Decision, Rate, Summary, rate, summarise


@dataclass(frozen=True)
class Band:
    label: str
    keys: frozenset[str]
    orgs: frozenset[str]


_LABELS = {
    "size": ("1 subscription", "2+ subscriptions"),
    "days": ("3-12 days", "13-22 days", "23-33 days"),
    "tenure": ("0 years", "1 year", "2 years", "3+ years", "unknown"),
}


def _band(label: str, rows: Sequence[Member]) -> Band:
    return Band(label, frozenset(x.key for x in rows), frozenset(x.org for x in rows))


def bands(members: Iterable[Member], factor: str) -> tuple[Band, ...]:
    """Bin one validated roster before looking at outcomes. Keep membership private."""
    if factor not in _LABELS:
        raise ValueError("Use one of size, days or tenure")
    rows = tuple(members)
    overall = _band("overall", rows)
    if len(overall.keys) != len(rows):
        raise ValueError("Duplicate membership")
    labels = _LABELS[factor]
    bins: list[list[Member]] = [[] for _ in labels]
    size = Counter(x.org for x in rows)
    for row in rows:
        if factor == "size":
            index = int(size[row.org] > 1)
        elif factor == "days":
            if type(row.days) is not int or not 3 <= row.days <= 33:
                raise ValueError("Expiry outside the 3-33 day design")
            index = 0 if row.days <= 12 else 1 if row.days <= 22 else 2
        else:
            if row.years is not None and (type(row.years) is not int or row.years < 0):
                raise ValueError("Invalid completed years")
            index = 4 if row.years is None else min(row.years, 3)
        bins[index].append(row)

    known = [_band(label, group) for label, group in zip(labels, bins)]
    unknown = ()
    if factor == "tenure":
        missing = known.pop()
        if len(missing.orgs) < 5:  # This includes an empty unknown band.
            return (overall,)
        unknown = (missing,)

    # Each merge consumes one bin, including an empty one.
    for _ in range(len(known) - 1):
        i = next((i for i, b in enumerate(known) if len(b.orgs) < 5), None)
        if i is None:
            return (*known, *unknown)
        # Stable minimum selects the left neighbour on a tie.
        neighbours = [j for j in (i - 1, i + 1) if 0 <= j < len(known)]
        j = min(neighbours, key=lambda k: len(known[k].orgs))
        a, b = sorted((i, j))
        left, right = known[a], known[b]
        known[a:b + 1] = [Band(
            f"{left.label} + {right.label}", left.keys | right.keys, left.orgs | right.orgs
        )]
    return (overall,)


def stratify(
    members: Iterable[Member], decisions: Iterable[Decision], factor: str
) -> tuple[tuple[Band, Summary], ...]:
    """Private summaries. Organisation outcomes refer to the entire cohort."""
    rows, results = tuple(members), tuple(decisions)
    groups = bands(rows, factor)
    if Counter((m.key, m.org) for m in rows) != Counter((d.key, d.org) for d in results):
        raise ValueError("Decisions must match roster membership and ownership")
    return tuple((b, summarise(results, keys=b.keys)) for b in groups)


@dataclass(frozen=True)
class Display:
    counts: dict[str, int | str]
    rates: dict[str, Rate | None]


def protect(
    atoms: Mapping[str, int],
    groups: Mapping[str, Sequence[str]],
    rates: Mapping[str, tuple[str, str]],
) -> Display:
    """Evaluate related count queries over one disjoint, fixed cell partition.

    Include every cell, even zeros, and use the same grain across all queries.
    Suppress any aggregate that uses a small atom. Changing any such atom to
    any count in 0..4 then leaves the entire display unchanged, including
    complements, Wilson endpoints and the suppression pattern itself.
    This does not account for external totals or constraints on the atoms.
    """
    if any(type(n) is not int or n < 0 for n in atoms.values()):
        raise ValueError("Expected non-negative integer counts")
    cells = {k: frozenset((k,)) for k in atoms}
    counts: dict[str, int | str] = {k: n if n >= 5 else "<5" for k, n in atoms.items()}
    for name, parts in groups.items():
        if name in atoms or not parts or isinstance(parts, str):
            raise ValueError("Each aggregate needs a new name and a list of atoms")
        keys = frozenset(parts)
        if len(keys) != len(parts) or not keys.issubset(atoms):
            raise ValueError("Duplicate or unknown atom")
        cells[name] = keys
        counts[name] = (
            "withheld" if any(atoms[k] < 5 for k in keys)
            else sum(atoms[k] for k in keys)
        )

    estimates = {}
    for name, pair in rates.items():
        if isinstance(pair, str) or len(pair) != 2 or any(k not in cells for k in pair):
            raise ValueError("Expected a named numerator and denominator")
        top, base = pair
        if not cells[top] <= cells[base]:
            raise ValueError("Numerator must be part of its denominator")
        n, d = counts[top], counts[base]
        # Require a visible, nonempty complement too.
        estimates[name] = (
            rate(n, d) if isinstance(n, int) and isinstance(d, int) and d > n else None
        )
    return Display(counts, estimates)
