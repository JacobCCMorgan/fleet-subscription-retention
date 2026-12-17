# Fleet subscription retention

**Which expiring subscriptions can a retention team count as renewed?**
A renewal may look complete on one export and show an unpaid balance on the next.
Reading each subscription as soon as possible lets the export schedule influence
the reported result. This library gives the whole expiry month a common observation
date and keeps unresolved cases in the population for follow-up.

## Run the synthetic example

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
matching. This package does not ingest raw exports, replay change logs, train a
forecast or certify a production cutoff.

## Test

In a clean virtual environment, install the development dependencies and run
the same checks as CI.

```sh
python -m pip install ".[dev]"
python -m pytest -q
python -m fsr.synthetic_demo
```

The tests cover identity conflicts, maturity boundaries, status precedence,
organisation outcomes and the command-line example. The runtime uses only
the standard library. See [LICENSE](LICENSE) for the MIT terms.
