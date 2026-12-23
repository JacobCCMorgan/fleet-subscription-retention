"""Find all admissible cuts of a dated snapshot, without consulting the evaluation endpoint."""
from collections import Counter
from itertools import permutations
from math import factorial

from .history import MAX_LINES_PER_DAY, _ends
from .rules import _day


def consistent_before(listed, earlier):
    """Reverse whole previous days jointly. None means evidence or search capacity is missing."""
    days = {}
    for day, changes in earlier:
        _day(day)
        backward = tuple((k, new, old) for k, old, new in changes)
        if any(a != b for _, a, b in backward):
            if len(set(k for k, _, _ in backward)) != len(backward):
                return None
            days.setdefault(day, Counter())[backward] += 1
    keys = tuple(listed)
    states = {tuple(listed.values())}
    for day, lines in sorted(days.items(), reverse=True):
        if sum(lines.values()) > MAX_LINES_PER_DAY:
            return None
        if any(k not in keys or listed[k] is None for line in lines for k, _, _ in line):
            return None
        states = {s for state in states for s in _ends(state, lines, keys)}
        if not states:
            return False
    return True


def boundary(listed, rows, *, prior=None, earlier=(), times=None, unique=True):
    """Test every order and snapshot position for one subscription on one day.

    Rows are iterables of (field, old, new) triples. Optional times are
    comparable instants, with None for unknowns. Prior is independently
    established state immediately before the day. Row positions identify
    observations and impose no chronology. Equal records retain multiplicity.
    A missing key or None on a touched snapshot field means unknown.
    A known blank inside an edit may still be represented by None.
    Enumerate up to eight changing rows (50,000 permutation budget).
    Each unchanged row is diagnosed separately across admissible paths,
    including any known times. It never supplies a cutoff or selects a path.
    """
    rows = [tuple(tuple(change) for change in row) for row in rows]
    earlier = [(day, tuple(changes)) for day, changes in earlier]
    times = list(times) if times is not None else [None] * len(rows)
    if len(times) != len(rows):
        raise ValueError("supply one timestamp or None per record")
    indices = [i for i, row in enumerate(rows) if any(a != b for k, a, b in row)]
    checks = dict.fromkeys(sorted(set(range(len(rows))).difference(indices)), "unknown")
    result = dict(noop=len(checks), noop_checks=checks, solutions=[], orders=0, starts=[], ends=[])
    touched = {k for i in indices for k, _, _ in rows[i]}
    if not unique or any(listed.get(k) is None for k in touched):
        return dict(result, code="missing evidence")
    if any(len({k for k, _, _ in rows[i]}) != len(rows[i]) for i in indices):
        return dict(result, code="repeated field")
    if len(indices) > MAX_LINES_PER_DAY or factorial(len(indices)) > 50000:
        return dict(result, code="search limit")
    prior = prior or {}
    contradicted = incomplete = False
    for order in permutations(indices):
        known = [times[i] for i in order if times[i] is not None]
        if known != sorted(known):
            continue
        start, state = dict(listed), dict(listed)
        seen = set()
        cuts = []
        for i in order:
            for k, a, b in rows[i]:
                if k not in seen:
                    start[k] = state[k] = a
                    seen.add(k)
        if any(start.get(k) != value for k, value in prior.items()):
            continue
        path = [state.copy()] if checks else []
        if state == listed:
            cuts.append(0)
        for pos, i in enumerate(order, 1):
            if any(state[k] != a for k, a, b in rows[i]):
                break
            state.update((k, b) for k, a, b in rows[i])
            if checks:
                path.append(state.copy())
            if state == listed:
                cuts.append(pos)
        else:
            if not cuts:
                continue
            valid = consistent_before(start, earlier)
            if valid is None:
                incomplete = True
                continue
            if not valid:
                contradicted = True
                continue
            result["orders"] += 1
            for j, code in checks.items():
                if code == "compatible" or not rows[j] or any(listed.get(k) is None for k, _, _ in rows[j]):
                    continue
                if len({k for k, _, _ in rows[j]}) != len(rows[j]):
                    continue
                checks[j] = "conflict"
                for cut, step in enumerate(path):
                    if any(step[k] != value for k, value, _ in rows[j]):
                        continue
                    if times[j] is not None:
                        if any(times[i] is not None and times[i] > times[j] for i in order[:cut]):
                            continue
                        if any(times[i] is not None and times[i] < times[j] for i in order[cut:]):
                            continue
                    checks[j] = "compatible"
                    break
            if start not in result["starts"]:
                result["starts"].append(start)
            if state not in result["ends"]:
                result["ends"].append(state)
            result["solutions"].extend((order, cut) for cut in cuts)
    if incomplete:
        checks.update(dict.fromkeys(checks, "unknown"))
        return dict(result, code="missing evidence")
    if not result["ends"]:
        if contradicted:
            return dict(result, code="earlier contradiction")
        if len(indices) == 1 and not prior:
            row = rows[indices[0]]
            if all(listed[k] in (a, b) for k, a, b in row):
                return dict(result, code="partial")
        return dict(result, code="no order")
    if len(result["ends"]) != 1:
        return dict(result, code="several ends")
    return dict(result, code="adopt" if indices else "no change")
