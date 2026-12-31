# Monthly renewal review

Use one fixed expiry cohort. Examples are synthetic. All row-level evidence belongs in private review.

### Building the expiry group

`build_roster(day, month, rows, truncated=early_rows)` requires a business day before the first day of the target month (`YYYY-MM`). Use Python dates for the roster day, each row's optional `snapshot` and field availability. The full input may contain later snapshots. Their contents are ignored. The independent cutoff input must contain only the roster snapshot. Omit `truncated` for a single build without the cross-check. A missing snapshot is an error. A snapshot with only excluded rows has an empty membership.

Pass normalised dictionaries. A missing `snapshot` asserts the roster day. Plain values assert that the same roster column was available that day. To supply explicit metadata, use `Field(value, "roster.contract", available, valid=True)` for the contract column and the corresponding source name for each other column. An incorrect column or late arrival fails even if the value is unchanged. This checks declared day-level availability. It cannot establish the actual export time. The second build compares every in-scope source key, field, validity flag, availability day, exclusion and derived member, independent of order. Keep the resulting trace and row keys private.

- Require a unique trimmed `key`, a full normalised `org`, `status`, `current_generation` and `expiry`. Keep qualifying suffixes in organisation keys and use identical normalisation in later snapshots. The first available key among `vin`, `unit` and `serial` must identify one qualifying row per organisation and key type. A collision aborts the build.
- The first matching exclusion wins. Check for missing organisation, internal account, test account identified by name, excluded equipment series, status other than active, generation other than current, invalid expiry and expiry outside the target month, in that order. Supply optional upstream booleans `internal`, `test_name`, `excluded_series` and `pilot` where applicable. A pilot flag alone never excludes a member.
- Use canonical ISO text for expiry and optional contract dates. A missing, invalid, quarantined or future contract leaves tenure unknown and contributes no contract match. Other fields must pass schema validation. Tenure counts completed anniversaries on the roster day. February 29 advances on February 28 in non-leap years. Days to expiry count calendar days from the roster day. Count organisation size only within the qualifying group.
