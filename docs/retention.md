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
