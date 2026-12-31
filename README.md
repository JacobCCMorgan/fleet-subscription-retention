# Fleet subscription retention

**Which expiring subscriptions can a retention team count as renewed?**
A renewal may look complete on one export and show an unpaid balance on the next.
Reading each subscription as soon as possible lets the export schedule influence
the reported result. This library gives the whole expiry month a common observation
date and keeps unresolved cases in the population for follow-up.

## The same renewal rate can hide different cases

In the [synthetic monthly review](examples/renewal/synthetic_review.md), the common snapshot
and the first mature snapshot per term both count **24 of 48 terms as renewed**.
They disagree on **12 terms**.
Six early renewals turn up unpaid on the common list. Six other terms initially look
expired but subsequently show a new term. A manager looking only at the rate would miss
both groups.

| Reading | Terms | Firms |
| --- | --- | --- |
| Common snapshot | 24/48 | 12/36 |
| First mature snapshot per term | 24/48 | 12/36 |
| Assumed day end | 30/48 | 18/36 |

Terms count renewals. Firms count only companies that renewed every term.
Use the common snapshot to flag **24 terms for review**. Of these, 12 did not renew
and 12 remain unresolved. The other views test timing assumptions.

The operating share is 50% across the expiry group and 66.7% among 36 known outcomes.
The 12 remaining terms need evidence. Excluding them changes the question.
Review billing holds separately from short extensions, closures and equipment replacement.

![Synthetic renewal shares by time to expiry](examples/renewal/synthetic_bands.svg)

| Days to expiry on roster day | 3-12 | 13-22 | 23-33 |
| --- | --- | --- | --- |
| Confirmed terms / all | 12/18 | 6/12 | 6/18 |

[Open the original figure](examples/renewal/synthetic_bands.svg?raw=1) or read the
[renewal contract and limitations](docs/renewal.md). All examples are fictional.
The comparison explains changes in classification. It estimates no collection or contact effect.

Rebuild the review and figure with Python 3.10 or later from the repository root.
The output directory must be new. Omit the write option to print the report.

```sh
PYTHONPATH=src python3 -m fsr.renewal.synthetic_report --write review-output
```

The original two-snapshot example below uses a different month.
The retention analysis follows time at risk in a separate population.

## Time at risk

**How much retention can the evidence support?** In a separate
[synthetic walkthrough](examples/synthetic/synthetic_report.md), two of
ten terms have confirmed exits. Treating the other eight as retained
misses a proxy exit, a retirement and a break in observation. The
calendar-time estimate is 67.5% under explicit assumptions.

![Synthetic daily exposure and risk sets](examples/synthetic/synthetic_risk.svg)

[Open the risk-set figure](examples/synthetic/synthetic_risk.svg?raw=1)
or [read the daily table](examples/synthetic/synthetic_report.md#daily-risk-sets).

## Run the snapshot example

Python 3.10 or later is sufficient. The example runs offline from the repository root.

```sh
PYTHONPATH=src python3 -m fsr.synthetic_demo
```

All examples, counts and test cases are fictional. In the August 2031 example, a
subscription looks renewed on September 25. The first snapshot that covers the
whole month, October 1, shows it as unpaid. The team should check that case before
claiming a renewal.

| Unit of analysis | Synthetic result |
| --- | --- |
| 6 subscriptions | 2 renewed, 2 not renewed, 1 extended, 1 pending |
| 5 organisations | 1 fully renewed, 1 partly renewed, 1 with none renewed, 2 undecided |

These counts describe contract terms. A closed subscription on a retired device
can reflect replacement. The counts cannot establish customer churn or revenue loss.

## Score one month

Pass a previously validated expiry cohort from one earlier snapshot and a mapping
of **complete** later snapshot dates to their full lists of rows. Here is a
one-subscription synthetic example.

```python
from fsr.cohort import score_cohort

base = [{"org": "A", "unit": "one", "expiry": "2031-08-03"}]
later = [{"org": "A", "unit": "one", "expiry": "2032-08-03", "status": "active"}]
result = score_cohort("2031-08", base, {"2031-10-01": later})
assert result["subscriptions"] == {"renewed": 1}
```

The return value includes counts, the selected date and a decision per input
subscription in input order. A reason and evidence accompany a doubtful match.
An absent category has count zero. A return value of `None` means that no supplied
date covers the whole month. Do not report a result until coverage is verified.

If a separate export register establishes the first eligible date, pass it as
`expected_snapshot="2031-10-01"` in the example above. The scorer raises
`ValueError` when that date is missing, too early or differs from the first
eligible date supplied. The check cannot select a more favourable date.

### What the caller must verify

- Select the eligible subscriptions and resolve duplicate base identities upstream.
  Use one row per subscription, all expiring in the requested month.
- Check source coverage, all statuses, the business time zone, the export cutoff
  and the availability of every earlier eligible snapshot before scoring. Each
  date must identify one complete snapshot through the previous calendar day.
  The library cannot establish completeness or infer a missing export.
- Supply reusable lists or tuples. Use only the fields below. Keys must be trimmed,
  case-consistent text. Represent absent keys with null or an empty string.
  Resolve known transfers, corrections, placeholder identifiers and swaps upstream.
  The scorer rejects common placeholders such as `N/A` and `unknown` in identity
  fields. The reserved values are listed in `fsr.rules.PLACEHOLDERS`.
  A match describes observable endpoints. It cannot reconstruct intervening events.
- Keep original files and identifiers outside the repository. Use synthetic or
  pseudonymous keys. The returned details preserve input order and should stay private.

| Field | Input contract |
| --- | --- |
| `org`, `vin`, `unit`, `serial` | Organisation and matching identifiers. Each cohort row needs an organisation and at least one matching key. |
| `expiry` | End of the current term. Required on the base row. Use YYYY-MM-DD for all dates. |
| `contract` | Optional original contract signing date. If both dates are present, signing must be on or before expiry. Reversed dates fail validation. |
| `returned` | Optional device return date. |
| `status` | Required on later rows. Active, inactive, deleted, unpaid, suspended or an explicit blank. Use blank, null or the string `none` only if a blank denotes a closed record in the source. |
| `current_generation` | Optional boolean for the later device. Null or absence means unknown. |

### How to interpret the outcome

1. **Select a date.** Wait 30 calendar days after month end, then choose the
   earliest supplied snapshot covering that day. A later revision cannot overwrite
   that selection while the original inputs are retained. The 30 days are an
   analysis assumption. `score_row` in `fsr.scoring` is a comparison only.
2. **Resolve identity.** Within an organisation, use the first key available on the
   base row in this order: VIN, unit, serial. Never fall back after a failed match.
   Hold missing or ambiguous matches. If two base rows uniquely claim the same
   later row, hold both. An observed device change alone cannot establish renewal.
3. **Apply rules in order.** Unpaid or suspended stays pending. An expiry moving
   forward at least 300 days requires active status for renewal. Otherwise that
   long move is a contradiction. A return date on a long move is flagged for
   review without changing this precedence. Moves of 1 to 299 days are extensions. Inactive
   devices of current or unknown generation stay pending. Remaining rows with a
   return date, deleted or blank status, or a retired inactive device count as
   not renewed. Other unresolved rows stay pending.
4. **Roll up by organisation.** Only fully decided groups can be all, partly or
   none renewed. One pending case or extension makes the organisation undecided.
   An organisation with one subscription cannot partly renew.

## Limitations

The first eligible snapshot is selected from the dates supplied. Without an
independently verified expected date, omitting an earlier export can change
the result. Date checks cannot detect every mapping mistake or prove that a
snapshot is complete. Unrecognised placeholders can create false matches.
Two observations cannot establish who paid or why a device was returned.

The scorer works in memory. It groups later rows by organisation and scans the
matching group for each subscription. Large individual fleets may require indexed
matching. The snapshot scorer uses no change log. Separate offline modules now
support normalised log replay. This package does not ingest raw exports, train
a forecast or certify a production cutoff.

## How far can the history be reconstructed?

The published examples, fixtures and tests are synthetic. The snapshot workflow was also
checked privately against operating records, using local identity resolution
and de-identified comparisons. Those inputs and private adapters are excluded.
These are offline checks. No deployment or business impact is claimed.

1. Record the business day, independently supported coverage cutoff and first
   known availability separately. Subtracting a day for maturity does not
   establish coverage. Preserve date labels. Convert offset-aware timestamps
   to America/Los_Angeles. A historical snapshot cannot be available on a
   local date before its business day, even when coverage is unknown.
   The confirmed coverage date cannot exceed the business day. A missing
   availability time stays unknown. Dates alone cannot establish order
   within a day. Do not infer the export time from the last edit.
2. Exclude the first and last days of each capped extract as independent
   sources. Require identical records including multiplicity on overlapping
   interior days. An agreeing pair still cannot prove source completeness.
3. Resolve organisations by full key with one-way name projection. Hold
   ambiguous names and conflicting rosters. Unit numbers can be reused.
   Candidate links include possible aliases and do not prove ownership.
   Check competing claims across the full cohort under both exchange policies.
   In `fsr.exchange`, `exchange` is the individual trace before collision checks.
   Aggregate the joint `outcome` only. Never sum single-row classifications.
   A retired-unit return flag requires a unique VIN match within the organisation
   and the same unit number.
4. Hold undated, unreadable or disputed changes with a reason before replay.
   Provide whole normalised records for one subscription at a time. Keep each
   row atomic, group by day and test admissible orders against the old values.
   A boundary snapshot can cut through a day. Use a common cut across fields.
   Accept only a unique end. Keep unresolved reasons such as `no order` or
   `search limit`. Neither file order nor a later answer selects a path.

Try an out-of-order day after installation. The input dates are fictional.

```sh
python - <<'PY'
from fsr.history import replay
day = "2024-01-09"
result = replay({"status": "active"}, [
    (day, [("status", "suspended", "inactive")]),
    (day, [("status", "active", "suspended")]),
])
assert result["reached"] and result["state"]["status"] == "inactive"
print(result["state"])
PY
```

### Input checks and review codes

A snapshot cannot cover a day later than its business day or known
availability day. A later availability timestamp does not extend coverage.
The boundary solver treats a missing snapshot key or `None` on an edited
field as missing evidence. An explicit blank in an event may instead be
a known old or new value. Never translate an unknown snapshot into a known
blank to resolve a cut.

Provide a whole attribution window to `candidates`. After a device change,
a closure can refer to the new serial. Include prior and possible subsequent
owners in the same organisation. Reuse can yield several candidates and
does not merge their unit histories. An empty set still requires a scope
check. Use `guarded_changes` for unit-scoped updates before replay. Handle
transfers, closures and unresolved identity changes separately.

Boundary search accepts up to eight changing rows per subscription per day,
under a 50,000 permutation budget. Forward replay accepts up to ten.
A whole row with no change does not constrain the answer. For resolvable
days `noop_checks` uses zero-based input positions. A row is compatible if
it can occur anywhere on at least one admissible path, in conflict if it
cannot, or unknown when evidence is insufficient. Each check stands alone.
These diagnostics never break ties. A row repeating a field is invalid
for replay if any value changes. If every value stays the same, a
repeated field makes only that row's diagnostic unknown.

## Evaluate one field and interval at a time

Fix uniquely paired subscriptions before scoring. Compare against carrying
the initial value forward on that same population. Retain unresolved rows.
In `fsr.evaluation`, unknown outcomes count as possible misses or matches.
A correct baseline at risk can lose a point, a wrong one can gain a point
and an unknown baseline permits either. Report the fallback that keeps prior
values separately. It measures a delivery policy.

Require independent snapshots, complete interior coverage, checked boundaries,
a real change, an imperfect baseline and at least two changed cases with
attributable, fully replayable chains. The observed-change and imperfect-baseline flags describe separate
requirements. They coincide for a known endpoint change when the only
baseline is the unmodified starting value. A trace may be wrong. Missing evidence
or inconclusive bounds yield **not assessable**. A nonpositive upper net
bound means **no improvement** when prerequisites hold. A strictly positive
lower net bound with at least 95% lower agreement means **net improvement**.
If even upper agreement is below 95% despite a positive lower net bound,
report **improvement below 95%**. Agreement alone, one replay or one extra
match cannot establish overall usefulness.

Expiry extensions do not demonstrate payment. Log dates lack times and their
zone may be unverified. An absent record does not rule out a hardware swap.
An observed cutoff in one export cannot establish another export's cutoff.

## Test the minimal installation

In a clean virtual environment, run the minimal CI checks. Tests that
require NumPy or DuckDB skip here. The full CI job exercises them too.
The minimal run reports six skips. Five are whole modules (two NumPy
modules and three SQL modules). One is an individual interval test.
A skipped module can contain several tests.

```sh
python -m pip install ".[dev]"
python -m pytest -q
python -m fsr.synthetic_demo
```

The tests cover identity conflicts, maturity boundaries, status precedence,
organisation outcomes and the command-line example. The core uses only
the standard library. See [LICENSE](LICENSE) for the MIT terms.

## Rebuild the synthetic retention report

Use a clean Python 3.10 or 3.12 environment for the pinned optional tools.
The original snapshot example and the point estimators need only
the standard library. NumPy adds whole-organisation resampling.

```sh
python -m pip install ".[stats]"
python -m fsr.retention.synthetic_report
```

To recreate the report and both figures, add `--write synthetic_output`
to the last command. The destination must be new. The report runs offline.
For the independent DuckDB checks and full test suite, install
`".[dev,stats,audit]"` and run `python -m pytest -q`.

![Synthetic day-ten sensitivity intervals](examples/synthetic/synthetic_scenarios.svg)

[Open the sensitivity figure](examples/synthetic/synthetic_scenarios.svg?raw=1)
or [read the interval table](examples/synthetic/synthetic_report.md#day-ten-sensitivity).

The two retirement scenarios agree because the synthetic closure has an
exact date. The intervals describe variation across resampled organisations.
Changing which departures count as events changes the retention estimate.
Check closure and replacement records before treating an exit as customer
loss. This small illustration cannot establish a population effect.

## Observation histories

See the [retention input contract](docs/retention.md) for the distinction
between existing subscriptions and new signings.
