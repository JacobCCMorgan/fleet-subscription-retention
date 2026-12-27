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
