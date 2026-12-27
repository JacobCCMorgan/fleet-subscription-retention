# Observation contract

The unit is a subscription, even when one organisation holds several.
Supply a Ledger of verified terms at one common business date. Resolve
identity, eligibility, time zones and conflicting source records upstream.
Use datetime.date, never a timestamp. These are analytical inputs, not a
parser or a way to verify a contract from an expiry date.

| Field | Meaning |
| --- | --- |
| key, org | Unique term identifier and a stable organisation identifier. None denotes an unknown organisation. |
| start | Original contract date. Without it only dated counts are possible. |
| spans | Ordered, non-overlapping evidence in (after, through]. A point carries no exposure. Mark time supported solely by an expiry proxy with proxy_only. |
| end | OPEN, RETURN, PROXY, RETIREMENT, UNKNOWN or CONFLICT. PROXY requires an independently qualified closure. UNKNOWN means closed without a located day. |
| closed | Observed return, individual retirement date or a disputed return date. Leave blank for an unlocated retirement. |
| expiry | Scheduled date. Only PROXY makes this an event. A future schedule can be known at the cutoff. |
| retirement_by | Optional verified upper date for RETIREMENT without an exact closed date. It must follow the end of the last positive span and cannot exceed the ledger cutoff. Apply the same year screen as for all other dates. This date alone does not establish an observed exit. |
| date_disputed | Boolean, False by default. Only a located RETURN or PROXY can carry this flag. A disputed date still counts in the ordinary and unknown counts for screening. Exclude the term from the opening group and both curves. Use CONFLICT for disputed status instead. |

Synthetic example: a term signed on the last day of the previous year
and returned on the first day of this year has one observed day if both
dates delimit a supported span. It is in the opening group. A term signed
on the first day is new. A later observation alone cannot put it or an
older interrupted subscription in the opening group.

## Time at risk

Use exposure.segments(term) for days since signing. A reporting Span clips
the evidence. With calendar=True the origin becomes the day before the
first included day. For example, (0, 2] and (5, 10] give seven supported
days and a final age of ten. Re-entry does not restore days three to five.
Join adjacent evidence and count a shared boundary once. A dated exit
after signing needs positive support on its day before clipping.

Use observed_years for tenure in a prespecified observation window.
The earliest supplied year starts the window. At an internal excluded
year, drop the rest of a crossing span. Require fresh evidence in a
later eligible year. An empty set contributes nothing. For a proxy-free
comparison, mark all dependent time, including any inferred bridge.
Without an exact retirement day, only use the last supported day to censor.

## Reading the risk table

Pass validated segments and positive reporting days to risk.risk_table.
Supply one time axis and a complete history per key. At t the risk set
contains enter < t <= leave. Remove events before censors at a tie.
Entries at t join after t. An interruption removes exposure until re-entry.
The product starts at one and multiplies by (n - d) / n using the current
subscription count n and event count d. Organisations are distinct known
keys, not the denominator. Missing identifiers never create firms.

Rows include the origin when present, requested days and every change.
at_risk and organisations precede removals. enter_after counts arrivals.
returns, proxies and assumed are events. retired, interrupted and
censored remove exposure without an event. survival is absent when reason
is set. A missing origin, any unsupported day or an unsupported tail blocks
extrapolation. Fewer than five known organisations blocks that point.
This diagnostic table is for internal checks on eligible spans. Apply
year eligibility before pooling. Never publish identifiable rows.

Independent censoring and comparable delayed entrants are assumptions.
Neither delayed entry nor censoring corrects selective record retention.

## Which number answers the question?

* For confirmed departures, divide observed returns by the opening group.
  This is a lower bound on documented exits. Do not subtract it from one
  to estimate retention.
* For retention through the cutoff, use the product limit in calendar
  days on that group. Include qualified proxies, censor administrative
  retirements and remove unsupported time. Do not compare a partial year
  to a full year as if their horizons were equal.
* For duration, use annual.tenure with the first observation year. It
  applies year screening and preserves contract age. Even an excluded
  first year requires fresh evidence before re-entry. A span whose first
  credited day falls in a withheld year contributes no time, even when
  it continues into a passing year. Supply a new supported span to resume.

Use annual.assign once per term. The policy range is calendar years 2000
through 2040 for all supplied dates. Count quarantined and undated rows
separately. A dated return wins over expiry, even for a disputed status
that cannot count as an ordinary exit. Next use a qualified proxy, then
a scheduled year for screening only. An administrative date by itself
does not establish a return. The optional omit_schedule audit drops only
that last source and never controls publication.

Block estimates if either denominator is zero, proxies are at least half
of ordinary exits, or unsupported terms exceed half of all assigned terms.
Return all reasons. A located ordinary exit without a start counts in the
first screen and as unknown in the second. An independent observation
point can support status without duration. A schedule alone cannot.
All segments must already have passed source reconciliation. Discard
unverified time upstream. Do not promote mere absence to active status.

annual.annual returns the original gate and one scenario. size counts the
opening terms, organisations the known distinct firms. observed, proxies,
retired, early_censors and followed partition the group by final evidence.
coverage counts ordinary exits or observation through the horizon.
strict_coverage excludes proxy exits even on the horizon. assumed overlaps
retired and never improves coverage. exit_share needs five opening firms.
retention also requires five at risk on the last day and continuous support.
Use annual_paths for internal checks only. If the endpoint fails, suppress
intermediate estimates too.

INDEPENDENT removes proxy-only time and rebuilds membership. EARLY and
LATE treat exact retirements as exits. For a bracket, supply retirement_by
as the verified upper endpoint and end the last span on the supported
lower endpoint. The alternatives assume departure at one endpoint each.
Without a bracket or an exact day neither invents an event. Comparisons
are sensitivity scenarios, not guaranteed bounds or confidence intervals.

A disputed ordinary exit day (date_disputed=True) still counts as
located for screening but also counts as unknown. Exclude the term from
both curves. A status conflict instead belongs to End.CONFLICT and
never enters the ordinary denominator. A verified return on the signing
day counts as a known ordinary exit even without a span, but adds no
time at risk. Reject unsupported dated exits after signing unless
explicitly disputed. Ignore schedules before
signing for year assignment. If a retirement bracket straddles the
opening without evidence at entry, the late scenario raises an error.
Resolve that ambiguity first. Never infer opening membership from the
later endpoint.

## Pointwise cluster intervals

bootstrap.intervals accepts a mapping of scenario names to eligible
segments on a common clock, positive horizons and an explicit integer
seed. The fictional example uses NumPy 2.2.6, PCG64 seed 81 and 2,000
draws. Sort the union of known firm keys. Draw as many integer indices
as there are firms with replacement. Apply each multiplicity to every
segment of every term at that firm. Reuse the stream across scenarios
and horizons. A firm drawn twice is still a single firm.

First require an eligible point in the original sample. Missing firm
keys block intervals for horizons after affected terms enter. Draws
recheck time support, not firm disclosure or yearly eligibility.
valid counts successful draws. failures groups unsuccessful draws by
reason. Return no limits if any draw fails. With complete support take
the values at zero-based indices round((B - 1) * p) for p equal to
0.025 and 0.975, rounding halves to even. Do not interpolate.
These intervals describe sampling variability under independent firms,
not uncertainty about unobserved events. A handful of firms is not
enough to validate nominal coverage.

The independent reference in tests/sql/synthetic_risk.sql expands days
from a second, hand-entered ledger. The test checks every risk count,
firm count, event count, daily product and opening denominator, with an
absolute tolerance of 1e-12 for floating point only. The minimal test
run skips the three modules that need NumPy or DuckDB. The full run
also compares the complete output byte for byte with examples/synthetic.
