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
