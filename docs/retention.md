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
For segments, join adjacent evidence and count a shared boundary once.
An exit dated after signing needs support from a positive span on the
exit day before clipping.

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
  it continues into a passing year. Screen each supplied span before
  joining adjacent time. A fresh span starting at the same boundary can
  therefore resume observation. If December 31 of a withheld year is
  both the first span's last day and the next span's open left boundary,
  the second span can contribute from January 1 of a passing year.
  Setting include_proxy=False removes proxy time from the curve. It
  keeps the original year decisions, even if removing the proxy exits
  from the screen would have allowed a withheld year to pass.

Use annual.assign once per term. The policy range is calendar years 2000
through 2040 for all supplied dates. After basic input validation,
annual.assign quarantines a term with any out-of-range date before
checking support for its exit day. Screening continues for other terms.
Count quarantined and undated rows separately.

A dated return wins over expiry, even for a disputed status
that cannot count as an ordinary exit. Next use a qualified proxy, then
a scheduled year for screening only. A schedule known at the cutoff
still counts toward that year's assigned total if it falls later in
the same year. It adds no observed exit. An administrative date by itself
does not establish a return. The optional omit_schedule audit drops only
scheduled assignments and never controls publication.

Block estimates if either denominator is zero, proxies are at least half
of ordinary exits, or unsupported terms exceed half of all assigned terms.
Return all reasons. The second screen counts an assigned term as unknown
if it lacks a start, has a disputed exit date, or has neither an ordinary
exit nor an observation span. A located ordinary exit without a start
still counts in the first screen.

With a start and no date dispute, use these rules for the second screen.

* An observation can support status even when the end is UNKNOWN or
  CONFLICT. An earlier year's span counts for a later scheduled year.
  A schedule alone cannot establish support.
* A qualified proxy counts as an ordinary exit even if all its time
  depends on the proxy or it expires on signing with no span.
* A retirement date alone does not count as an ordinary exit. A term
  retired on signing with no span counts as unknown. A point on that
  day can establish status without adding time at risk.

All segments must already have passed source reconciliation. Discard
unverified time upstream. Do not promote mere absence to active status.

annual.annual returns the original gate and one scenario. size counts the
opening terms, organisations the known distinct firms. observed, proxies,
retired, early_censors and followed partition the group by final evidence.
An undated retirement counts as retired if its last supported period ends
on or before the horizon, even if an isolated point follows. If it has any
supported time after the horizon, classify it like an open term. In all
other cases, a point at the horizon after support ended earlier leaves the
term in early_censors. Only a positive period ending in ordinary censoring
at the horizon counts as followed.

coverage counts ordinary exits or observation through the horizon.
strict_coverage excludes proxy exits even on the horizon. In MAIN, a
proxy that expires later can still support follow-up through the horizon
and count in strict_coverage. INDEPENDENT removes that proxy-only time
before assessing follow-up. assumed overlaps retired and never improves
coverage. exit_share needs five opening firms.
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
explicitly disputed. Ignore schedules before signing for year assignment.

In LATE, annual.annual raises an error if a retirement bracket straddles
the opening without evidence at entry, even for a withheld year.
annual_paths checks the annual gate first. If that gate withholds the
year, it returns an empty tuple before checking for an ambiguous bracket.
For passing years both functions require resolution of the ambiguity.
Never infer opening membership from the later endpoint.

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
reason. For each scenario and horizon, withhold both limits if any draw
fails at that point. A failure at a later horizon leaves valid intervals
at earlier horizons intact. With complete support take the values
at zero-based indices round((B - 1) * p) for p equal to 0.025 and 0.975,
rounding halves to even. Do not interpolate.
These intervals describe sampling variability under independent firms,
not uncertainty about unobserved events. A handful of firms is not
enough to validate nominal coverage.

The independent reference in tests/sql/synthetic_risk.sql expands days
from a second, hand-entered ledger. The test checks every risk count,
firm count, event count, daily product and opening denominator, with an
absolute tolerance of 1e-12 for floating point only. The minimal test
run skips the three retention modules that need NumPy or DuckDB and the individual
test of interval failures by horizon, which requires NumPy. The full run
also compares the complete output byte for byte with examples/synthetic.
