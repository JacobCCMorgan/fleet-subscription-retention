# Monthly renewal review

Use one fixed expiry cohort. Examples are synthetic. All row-level evidence belongs in private review.

### Building the expiry group

`build_roster(day, month, rows, truncated=early_rows)` requires a business day before the first day of the target month (`YYYY-MM`). Use Python dates for the roster day, each row's optional `snapshot` and field availability. The full input may contain later snapshots. Their contents are ignored. The independent cutoff input must contain only the roster snapshot. Omit `truncated` for a single build without the cross-check. A missing snapshot is an error. A snapshot with only excluded rows has an empty membership.

Pass normalised dictionaries. A missing `snapshot` asserts the roster day. Plain values assert that the same roster column was available that day. To supply explicit metadata, use `Field(value, "roster.contract", available, valid=True)` for the contract column and the corresponding source name for each other column. An incorrect column or late arrival fails even if the value is unchanged. This checks declared day-level availability. It cannot establish the actual export time. The second build compares every in-scope source key, field, validity flag, availability day, exclusion and derived member, independent of order. Keep the resulting trace and row keys private.

- Require a unique trimmed `key`, a full normalised `org`, `status`, `current_generation` and `expiry`. Keep qualifying suffixes in organisation keys and use identical normalisation in later snapshots. The first available key among `vin`, `unit` and `serial` must identify one qualifying row per organisation and key type. A collision aborts the build.
- The first matching exclusion wins. Check for missing organisation, internal account, test account identified by name, excluded equipment series, status other than active, generation other than current, invalid expiry and expiry outside the target month, in that order. Supply optional upstream booleans `internal`, `test_name`, `excluded_series` and `pilot` where applicable. A pilot flag alone never excludes a member.
- Use canonical ISO text for expiry and optional contract dates. A missing, invalid, quarantined or future contract leaves tenure unknown and contributes no contract match. Other fields must pass schema validation. Tenure counts completed anniversaries on the roster day. February 29 advances on February 28 in non-leap years. Days to expiry count calendar days from the roster day. Count organisation size only within the qualifying group.

### Reading the same expiry group at different times

Pass a nonempty roster with canonical full organisation keys to
`compare(roster, snapshots, exchanges=..., conditional=...)`. Supply all verified lists as
nonempty sequences keyed by ISO business day. Verify coverage and exchange records upstream.
A list dated on a day normally covers the previous day. The history of exports cannot be
inferred from these rows. Omission of a list may change the result.

1. The common reading selects the first snapshot covering month end plus 30 days.
   Use only this view to route work.
2. The individual comparison selects the first snapshot covering each expiry plus 30 days.
   Even then, check claims against the **whole** roster on that snapshot.
3. Optionally pass `DayEnd(common_day, traces_by_member_key)`. Assume the common list includes
   that day's edits. Undo eligible edits to recover the start of the day. Coverage stays
   fixed. This is a hypothetical export time. It does not prove the time of any list.

Each reading returns the chosen business day, coverage, mode, outcome, detailed reason,
flags, match diagnostic and boundary check. No eligible date means immature without a
decision. Use the existing vehicle matching and exchange hold policy. Missing or multiple
matches, exchanges and shared claims stay pending. For each snapshot, include exchanges from the roster day through the last covered day,
both inclusive. The later row needs explicit status, expiry and returned columns.
A missing column or null status on a unique match forces
review. A confirmed blank status is represented by an empty string. Standard snapshot
rules apply to explicit null dates, a move of at least 300 days and device changes.
Preserve the selected snapshot's flags. A device change by itself never decides renewal.

Only submit independently linked, complete status-only histories to the conditional view.
Use `Trace(edits, unique, earlier, next_start)` with normalised before/after pairs, previous
dated edits and an optional independently known status at the start of the following day.
A missing trace leaves the list as given.
A blank status in a transition stops the entire comparison when that history is evaluated.
Omit that history and keep the snapshot for that subscription until the edits are verified.
Changes in other fields need separate review.
A reversal needs unique attribution, one start, one end, every feasible cut after all
changing records and no earlier contradiction. A conflicting next-day start can veto it.
A missing next-day observation is no confirmation. Ambiguity, failed linkage and bounded
search failures retain the common decision and a diagnostic. No sensitivity view changes
the operating queue.

### From subscription decisions to company outcomes

Build one tuple of `Decision(key, org, outcome, reason, flags)` from each reading separately.
Use unique subscription keys and full canonical organisation keys from the roster, one complete
expiry cohort and a single cutoff policy. Supply nonempty trimmed text, including each reason
and each flag. Flags form a tuple without duplicates. `summarise` rejects duplicate subscription
keys. It cannot establish that upstream data are complete or all from the same reading.

- `summary.outcomes` counts renewed, not renewed, pending, extended and immature separately.
  In `summary.subscriptions` a short extension joins pending. Immature stays separate.
- A pending or extended subscription makes the organisation undecided, even with immature
  subscriptions. Otherwise any immature member makes it immature. With all outcomes known,
  report all renewed, none renewed or partly renewed. Partial renewal is known.
- `summarise(decisions, keys=group)` takes a set of subscription keys from the whole cohort.
  Subscription metrics use only that set. For each organisation touched by the set, company
  metrics count its **whole cohort** outcome once. The same company can appear in several
  groups. Do not add company counts across groups.
- Each table carries total and known denominators, counts, `all_rates` and `known_rates`.
  A rate gives the numerator, denominator, fraction and two-sided 95% Wilson limits using
  z = 1.959963984540054. At zero denominator the fraction and both limits are absent.
  Limits describe one cell. Shared organisations can make subscription intervals too narrow.
  Company intervals describe a different unit.
- Scenario bounds use the full denominator. At the lower bound only observed renewals count.
  At the upper bound, pending and immature subscriptions can renew. A company cannot reach
  full renewal with even one known nonrenewal. These are sensitivity limits, not statistical
  intervals or forecasts.
- `reason_rates[(category, reason)]` shows the number of distinct organisations, a rate over
  all selected subscriptions and a rate within the category. The within denominator pools
  short extensions with pending. Reasons present elsewhere in this reading have zero counts
  in groups where absent. Raw reason and flag counts cover only selected rows. Multiple flags
  may apply to one row. Keep keys, the firm map, exact counts and unprotected reports private.

The optional DuckDB reference in `tests/sql/synthetic_renewal.sql` starts from synthetic
decisions. It checks both grains, reason support, alternative denominators, scenario
bounds and interval endpoints for the whole cohort, a selection and an empty group.

Use `review.decisions(readings)` on one complete view from `compare`.
Pass only its common view to `review.worklist`. Every mature unresolved or
nonrenewed row gets one review task. Reconcile identities before assigning
closures. Check billing holds, short extensions, activation and device
replacement separately. Renewals and immature rows do not enter this queue.
The queue lists questions for a reviewer. No payment or contact is inferred.

### Strata and joint disclosure checks

Use `bands(roster.members, factor)` before looking at outcomes. Choose a single factor.

| Factor | Ordered bins |
| --- | --- |
| `size` | One or at least two subscriptions in this roster |
| `days` | 3-12, 13-22 and 23-33 days to expiry, inclusive. Other leads are outside this design and raise an error. |
| `tenure` | Zero, one, two or at least three completed years as of the roster day. Unknown tenure has a separate bin. |

Start with the leftmost band containing fewer than five distinct organisations. Combine it with the adjacent known band with fewer organisations, preferring the left on ties. Take the union of organisation keys and restart from the left. Use only the overall cohort if a size band falls short, only one known band remains, or the unknown tenure band has fewer than five organisations, **even when empty**. Never merge unknown tenure with known tenure.

`stratify(roster.members, decisions, factor)` returns private (band, summary) pairs. The subscription counts are local to the band. Each represented organisation contributes once in that band, with its outcome over the entire cohort. Never add those organisation counts across bands.

For the synthetic display, use `protect(atoms, groups, rates)` once for related panels at a single grain. Predefine disjoint cells including zeros, such as the joint outcomes at two cutoffs. Pass their counts by name, name each aggregate with its list of distinct cell names, and request each rate as a pair of numerator and denominator names. Include every contributing cell. The numerator must be a subset of the denominator. A projecting panel may omit entries but must never add derived values from the private tables.

A cell below five, including zero, displays as `<5`. Any aggregate touching it displays as `withheld`. A rate and both Wilson limits are absent (`None`) unless the numerator, denominator and a nonempty complement are all visible or computable from visible cells. For example, two hidden counts below five with a published sum of eight would both have to equal four. With this suppression rule, changing any hidden cell anywhere from zero to four cannot alter the display, even when equations from multiple panels are combined.

This guarantee assumes fixed names and membership definitions, independently variable counts and no outside constraints. It does not cover external totals, links between units, structural zeros, data-dependent labels or a separate release. Withhold a panel if those assumptions cannot be established. Exact examples are fictional.

### Reproducible review

Run the command in the [project overview](../README.md) with a fresh output path.
The installed package also accepts `python -I -m fsr.renewal.synthetic_report`.
Without arguments the command prints Markdown. With `--write DIR` it creates
`synthetic_review.md` and `synthetic_bands.svg` together. The chart uses all
subscriptions in each lead-time band. Its adjacent table carries both units.

The [fixture](../examples/renewal/synthetic_review.md) uses a June 28, 2035 roster.
Each of six blocks has four single-term and two two-term companies. A billing hold,
a short extension, a deletion and an older device closing each generate a different
check. The activation of a later term offsets the earlier apparent renewal in the
individual count. Only the assumed status reversal changes the common count in the
conditional scenario. Six repeated blocks make differences easy to trace. They provide
no evidence about real prevalence or independent sampling.

For the exact inputs use `walkthrough()` in `fsr.renewal.synthetic_report`. The
returned roster and readings are synthetic. For other inputs keep source metadata,
keys, review tasks, unresolved observations and exact summaries private. Do not
publish tables solely on the basis of the suppression demonstration.

With the development and audit extras installed, run
`python -m pytest -q tests/test_synthetic_renewal_sql.py tests/test_synthetic_walkthrough_sql.py`.
The first query builds independent fictional rows and checks both denominators,
reasons, bounds and Wilson limits. The second checks each term against a separate
eight-term specification before aggregating the three readings. The SQL checks
are skipped in the minimal installation.
