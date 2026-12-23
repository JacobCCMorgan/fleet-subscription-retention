"""Resolve identity candidates without reading the snapshot used for evaluation."""
from collections import defaultdict

from .history import identity_tokens
from .changelog import normalise_unit


def candidates(snapshot, records):
    """Return sets of possible source positions, one per input record.

    The snapshot maps opaque row positions to normalised subscriptions.
    Each record has (candidate organisations, unit, changes, device).
    Supply a device only when it is the source identifier of a closure.
    Changes within each record are atomic. A unit rename or vehicle
    identifier correction connects both sides to the recorded unit.
    Co-occurrence proposes a possible owner, never an order or proof.
    """
    index = defaultdict(set)
    for position, row in snapshot.items():
        org = row.get("org")
        if not org:
            raise ValueError("missing source organisation")
        for field in ("unit", "vin", "serial"):
            value = normalise_unit(row.get(field))
            if value:
                index[org, field, value].add(position)

    links, groups = defaultdict(set), []
    for orgs, unit, changes, serial in records:
        tokens = set(identity_tokens(unit, changes))
        if normalise_unit(serial):
            tokens.add(("serial", normalise_unit(serial)))
        group = set()
        for org in orgs:
            if not org:
                raise ValueError("empty organisation candidate")
            local = {(org, name, value) for name, value in tokens}
            group.update(local)
            for key in local:
                links[key].update(local)
        groups.append(group)

    answers = {}
    for key in links:
        if key in answers:
            continue
        keys, todo = {key}, [key]
        while todo:
            for adjacent in links[todo.pop()] - keys:
                todo.append(adjacent)
                keys.add(adjacent)
        positions = frozenset(i for k in keys for i in index.get(k, ()))
        answers.update((k, positions) for k in keys)
    return [frozenset(i for k in group for i in answers[k]) for group in groups]


def guarded_changes(unit, changes):
    """Require the recorded unit to exist at the time of an edit."""
    edits = list(changes)
    name = normalise_unit(unit)
    renames = [(a, b) for k, a, b in edits if k == "unit"]
    if renames:
        if not name or any(name not in pair for pair in renames):
            raise ValueError("unit conflicts with the rename")
    elif name and any(a != b for k, a, b in edits):
        edits.append(("unit", name, name))
    return edits
