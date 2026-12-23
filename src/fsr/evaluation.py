"""Evaluate replay against carry-forward on a previously fixed population."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Case:
    """Correctness at the endpoint, with None for unknown evidence.

    'traced' requires an attributable dated change for this exact field,
    valid transitions and a unique end. A wrong prediction can still be traced.
    """
    baseline: bool | None
    reconstructed: bool | None
    traced: bool

    def __post_init__(self):
        if not all(type(x) is bool or x is None for x in (self.baseline, self.reconstructed)):
            raise ValueError("use booleans or unknown")
        if type(self.traced) is not bool or (self.traced and self.reconstructed is None):
            raise ValueError("invalid replay evidence")
        if self.baseline is None and self.reconstructed is not None:
            raise ValueError("the paired comparison requires a known baseline")
        if self.baseline is False and self.reconstructed is not None and not self.traced:
            raise ValueError("changed rows require an attributable chain")


def evaluate(cases, *, population, independent, covered, checked):
    """One field and interval. Supply every member, including unresolved cases."""
    cases = tuple(cases)
    if type(population) is not int or len(cases) != population:
        raise ValueError("population differs from the fixed denominator")
    if any(type(v) is not bool for v in (independent, covered, checked)):
        raise ValueError("explicit evidence flags required")
    if any(not isinstance(c, Case) for c in cases):
        raise TypeError("expected Case instances")
    changed = sum(c.baseline is False for c in cases)
    traced = sum(c.baseline is False and c.traced for c in cases)
    base = sum(c.baseline is True for c in cases)
    correct = sum(c.reconstructed is True for c in cases)
    wrong = sum(c.reconstructed is False for c in cases)
    unknown = population - correct - wrong
    restored = sum(c.baseline is False and c.reconstructed is True for c in cases)
    errors = sum(c.baseline is True and c.reconstructed is False for c in cases)
    missing = sum(c.baseline is None for c in cases)
    uncertain_good = sum(c.baseline is True and c.reconstructed is None for c in cases)
    uncertain_bad = sum(c.baseline is False and c.reconstructed is None for c in cases)
    net = restored - errors
    low, high = net - uncertain_good - missing, net + uncertain_bad + missing
    # With a carry-forward baseline and comparable endpoints, every
    # observed change is a baseline miss. Report both requirements.
    pre = dict(independent=independent, covered=covered, checked=checked,
               observed_change=changed > 0, imperfect=base + missing < population, repeated=traced >= 2)
    verdict = "not assessable"
    if population and all(pre.values()):
        if high <= 0:
            verdict = "no improvement"
        elif low > 0 and correct * 100 >= 95 * population:
            verdict = "net improvement"
        elif low > 0 and (correct + unknown) * 100 < 95 * population:
            verdict = "improvement below 95%"
    return dict(population=population, baseline_correct=base, baseline_unknown=missing,
                changed=changed, traced_changes=traced, restored=restored, errors=errors,
                confirmed=correct, incorrect=wrong, unknown=unknown,
                uncertain_good=uncertain_good, uncertain_bad=uncertain_bad,
                net_bounds=(low, high), correct_bounds=(correct, correct + unknown),
                fallback_correct_bounds=(base + net, base + net + missing),
                fallback_net=net, prerequisites=pre, verdict=verdict)
