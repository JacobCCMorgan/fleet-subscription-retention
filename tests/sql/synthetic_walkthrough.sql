-- Synthetic eight-term block. Each firm keeps its whole-month result in every band.
CREATE TEMP VIEW expected AS
WITH pattern(firm, suffix, gap, common, individual, conditional) AS (VALUES
    ('A', '',   3, 'pending',     'renewed',     'renewed'),
    ('B', '',  18, 'extended',    'extended',    'extended'),
    ('C', '',  33, 'not renewed', 'not renewed', 'not renewed'),
    ('D', 'a',  3, 'renewed',     'renewed',     'renewed'),
    ('D', 'b', 33, 'not renewed', 'not renewed', 'not renewed'),
    ('E', 'a', 18, 'renewed',     'renewed',     'renewed'),
    ('E', 'b', 33, 'renewed',     'renewed',     'renewed'),
    ('F', '',   3, 'renewed',     'pending',     'renewed')
), modes(policy) AS (VALUES ('common'), ('individual'), ('conditional'))
SELECT policy, firm || block || suffix AS sid, 'GROUP ' || firm || block AS org, gap,
       CASE policy WHEN 'common' THEN common WHEN 'individual' THEN individual ELSE conditional END AS outcome
FROM pattern CROSS JOIN modes CROSS JOIN range(1, 7) blocks(block);

CREATE TEMP VIEW terms AS
SELECT policy, sid, org, expiry - roster_day AS gap, outcome,
       count(*) OVER (PARTITION BY policy, org) AS size_in_month
FROM roster JOIN readings USING (sid, org);

CREATE TEMP VIEW firms AS
SELECT policy, org, bool_and(outcome <> 'not renewed') AS possible,
       CASE WHEN bool_or(outcome IN ('pending', 'extended')) THEN 'undecided'
            WHEN bool_or(outcome = 'immature') THEN 'immature'
            WHEN bool_and(outcome = 'renewed') THEN 'all renewed'
            WHEN bool_and(outcome = 'not renewed') THEN 'none renewed'
            ELSE 'partly renewed' END AS joint
FROM terms GROUP BY policy, org;

WITH memberships AS (
    SELECT *, unnest(['all', 'block ' || substr(sid, 2, 1),
                      CASE WHEN gap <= 12 THEN '3-12 days'
                           WHEN gap <= 22 THEN '13-22 days' ELSE '23-33 days' END,
                      IF(size_in_month = 1, '1 subscription', '2+ subscriptions')]) AS band
    FROM terms
), counts AS (
    SELECT policy, band, list(sid ORDER BY sid) AS ids,
           count(*) AS subscriptions,
           count(*) FILTER (outcome IN ('renewed', 'not renewed')) AS decided,
           count(*) FILTER (outcome = 'renewed') AS renewed,
           count(*) FILTER (outcome <> 'not renewed') AS upper_count
    FROM memberships GROUP BY policy, band
), companies AS (
    SELECT policy, band, count(*) AS organisations,
           count(*) FILTER (joint NOT IN ('undecided', 'immature')) AS resolved,
           count(*) FILTER (joint = 'all renewed') AS full_count,
           count(*) FILTER (joint = 'none renewed') AS none_count,
           count(*) FILTER (joint = 'partly renewed') AS mixed_count,
           count(*) FILTER (possible) AS feasible
    FROM (SELECT DISTINCT policy, band, org FROM memberships)
    JOIN firms USING (policy, org) GROUP BY policy, band
)
SELECT policy, band, ids, subscriptions, decided, renewed, upper_count,
       organisations, resolved, full_count, none_count, mixed_count, feasible
FROM counts JOIN companies USING (policy, band)
ORDER BY policy, band;
