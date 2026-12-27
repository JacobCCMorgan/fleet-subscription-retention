"""Optional NumPy whole-organisation percentile bootstrap."""
from collections import Counter
from fractions import Fraction
from dataclasses import dataclass

import numpy as np

from .risk import _prepare, _sweep


@dataclass(frozen=True)
class Interval:
    lower: float | None
    upper: float | None
    valid: int
    failures: tuple[tuple[str, int], ...]
    reason: str | None


def _counts(firms, repeats, seed):
    rng = np.random.Generator(np.random.PCG64(seed))
    for _ in range(repeats):
        draw = rng.integers(0, len(firms), size=len(firms), dtype=np.int64)
        yield {key: int(n) for key, n in zip(firms, np.bincount(draw, minlength=len(firms))) if n}


def _trials(schedule, weights, days):
    for weight in weights:
        yield {row.day: row.reason or row.survival
               for row in _sweep(schedule, weights=weight) if row.day in days}


def _summarise(values):
    errors = Counter(x for x in values if isinstance(x, str))
    n = len(values)
    if errors:
        return Interval(None, None, n - sum(errors.values()), tuple(sorted(errors.items())),
                        "incomplete support across draws")
    ordered = sorted(values)
    # Exact rational indices with ties to even, avoiding binary rounding at a half.
    lo = round(Fraction(n - 1, 40))
    hi = round(Fraction((n - 1) * 39, 40))
    return Interval(ordered[lo], ordered[hi], n, (), None)


def intervals(series, days, *, seed: int, repeats: int = 2000) -> dict[str, dict[int, Interval]]:
    """Pair scenarios by sampling the sorted union of all known firms each time.

    Give each name a complete set of eligible paths on the same clock.
    A withheld point or missing cluster key prevents sampling that point.
    """
    if type(repeats) is not int or repeats < 2 or type(seed) is not int or seed < 0:
        raise ValueError("use at least two draws and a nonnegative integer seed")
    if not series:
        raise ValueError("supply a comparison family")
    paths = {name: tuple(parts) for name, parts in series.items()}
    days = tuple(days)
    schedules = {name: _prepare(parts, days) for name, parts in paths.items()}
    firms = sorted({s.org for parts in paths.values() for s in parts if s.org is not None})
    output = {name: {} for name in paths}
    for name, schedule in schedules.items():
        keep = {}
        missing = min((s.enter for s in paths[name] if s.org is None), default=None)
        for row in _sweep(schedule):
            if row.day not in days:
                continue
            reason = row.reason
            if missing is not None and missing < row.day:
                reason = reason or "unknown organisation"
            if reason:
                output[name][row.day] = Interval(None, None, 0, (), reason)
            else:
                keep[row.day] = []
        if keep:
            # Resetting the same stream pairs draws without storing a dense matrix.
            for trial in _trials(schedule, _counts(firms, repeats, seed), keep):
                for day, value in trial.items():
                    keep[day].append(value)
            output[name].update({day: _summarise(values) for day, values in keep.items()})
    return output
