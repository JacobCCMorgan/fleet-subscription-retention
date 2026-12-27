# Synthetic retention walkthrough

All terms and firms are fictional. The window covers only the first ten days of 2035.
This example demonstrates a method. It does not measure business performance.

The opening group has 10 subscriptions at 9 organisations.
Observed exits account for 2/10 (20.0%).
That is a documented minimum. Its complement ignores censoring and proxy exits.

The year screen has 1/3 proxy exits and 0/3 assignments without evidence.
Coverage is 9/10, or 8/10 when proxy endpoints do not count.

## Daily risk sets

| Day | Terms | Firms | Entries after day | Returns | Proxies | Gaps | Retired | Other censors | Retention |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 10 | 9 | 0 | 1 | 0 | 0 | 0 | 0 | 0.9000 |
| 2 | 9 | 9 | 0 | 0 | 0 | 1 | 0 | 0 | 0.9000 |
| 3 | 8 | 8 | 0 | 0 | 0 | 0 | 0 | 0 | 0.9000 |
| 4 | 8 | 8 | 0 | 0 | 1 | 0 | 0 | 0 | 0.7875 |
| 5 | 7 | 7 | 1 | 0 | 0 | 0 | 0 | 0 | 0.7875 |
| 6 | 8 | 8 | 0 | 0 | 0 | 0 | 1 | 0 | 0.7875 |
| 7 | 7 | 7 | 0 | 0 | 0 | 0 | 0 | 0 | 0.7875 |
| 8 | 7 | 7 | 0 | 1 | 0 | 0 | 0 | 0 | 0.6750 |
| 9 | 6 | 6 | 0 | 0 | 0 | 0 | 0 | 0 | 0.6750 |
| 10 | 6 | 6 | 0 | 0 | 0 | 0 | 0 | 6 | 0.6750 |

Term j contributes on days one and two, then six through ten.
The main product is (9/10) x (7/8) x (6/7). The first risk set includes two terms at one firm.

## Day-ten sensitivity

| Rule | Opening terms | Events | Retention | 95% interval | Valid draws | Failed draws |
| --- | --- | --- | --- | --- | --- | --- |
| Qualified proxies | 10 | 3 | 0.675000 | 0.388889 to 1.000000 | 2000 | 0 |
| Independent evidence | 10 | 2 | 0.771429 | 0.500000 to 1.000000 | 2000 | 0 |
| Retirement at lower end | 10 | 4 | 0.590625 | 0.311688 to 0.888889 | 2000 | 0 |
| Retirement at upper end | 10 | 4 | 0.590625 | 0.311688 to 0.888889 | 2000 | 0 |

Without proxy evidence, term b is censored on day three. Check its closure evidence first.
Both retirement assumptions agree because the example has an exact retirement day.
Check replacement records before reading an administrative exit as a customer loss.

The intervals use 2,000 paired organisation draws with PCG64 seed 81.
Nine firms illustrate the mechanics only. Percentile coverage can be poor with few clusters.
Scenario differences are not treatment effects, forecasts or bounds on true retention.
