-- Independent synthetic ledger. Scope affects membership, never the company outcome.
WITH ledger(sid, org, status, reason, focus) AS (VALUES
    ('A1', 'A', 'renewed',     'new term',  true),
    ('A2', 'A', 'renewed',     'new term',  false),
    ('B1', 'B', 'not renewed', 'returned',  false),
    ('B2', 'B', 'not renewed', 'returned',  false),
    ('C1', 'C', 'renewed',     'new term',  true),
    ('C2', 'C', 'not renewed', 'returned',  false),
    ('D1', 'D', 'not renewed', 'closed',    false),
    ('D2', 'D', 'pending',     'billing',   true),
    ('E1', 'E', 'renewed',     'new term',  true),
    ('E2', 'E', 'extended',    'extension', false),
    ('F1', 'F', 'immature',    'wait',      true),
    ('G1', 'G', 'pending',     'billing',   false),
    ('G2', 'G', 'immature',    'wait',      true),
    ('H1', 'H', 'renewed',     'new term',  false),
    ('I1', 'I', 'pending',     'review',    false)
), scopes(band) AS (VALUES ('month'), ('focus'), ('empty')),
members AS (
    SELECT band, sid, org, reason, IF(status = 'extended', 'pending', status) AS label
    FROM scopes CROSS JOIN ledger WHERE band = 'month' OR (band = 'focus' AND focus)
), companies AS (
    SELECT org,
        CASE WHEN count(*) FILTER (status IN ('pending', 'extended')) > 0 THEN 'undecided'
             WHEN count(*) FILTER (status = 'immature') > 0 THEN 'immature'
             WHEN bool_and(status = 'renewed') THEN 'all renewed'
             WHEN bool_and(status = 'not renewed') THEN 'none renewed'
             ELSE 'partly renewed' END AS label,
        bool_and(status <> 'not renewed') AS feasible
    FROM ledger GROUP BY org
), observations AS (
    SELECT band, 'subscription' AS grain, label, label <> 'not renewed' AS feasible FROM members
    UNION ALL
    SELECT band, 'organisation', label, feasible
    FROM (SELECT DISTINCT band, org FROM members) JOIN companies USING (org)
), categories(grain, label, decided) AS (VALUES
    ('subscription', 'renewed', true), ('subscription', 'not renewed', true),
    ('subscription', 'pending', false), ('subscription', 'immature', false),
    ('organisation', 'all renewed', true), ('organisation', 'none renewed', true),
    ('organisation', 'partly renewed', true), ('organisation', 'undecided', false),
    ('organisation', 'immature', false)
), totals AS (
    SELECT band, grain, label, decided, count(o.label) AS k, count(*) FILTER (feasible) AS possible
    FROM scopes CROSS JOIN categories LEFT JOIN observations o USING (band, grain, label)
    GROUP BY ALL
), cells AS (
    SELECT *, sum(k) OVER w AS n, sum(IF(decided, k, 0)) OVER w AS known,
           sum(possible) OVER w AS best
    FROM totals WINDOW w AS (PARTITION BY band, grain)
), causes AS (
    SELECT band, label, reason, count(sid) AS k, count(DISTINCT org) AS support
    FROM scopes CROSS JOIN (SELECT DISTINCT label, reason FROM members)
    LEFT JOIN members USING (band, label, reason) GROUP BY ALL
), fractions AS (
    SELECT band, grain, label, '' AS reason, 'all' AS basis, k, n, NULL AS support FROM cells
    UNION ALL
    SELECT band, grain, label, '', 'known', k, known, NULL FROM cells WHERE decided
    UNION ALL
    SELECT band, grain, label, '', 'minimum', k, n, NULL FROM cells WHERE label IN ('renewed', 'all renewed')
    UNION ALL
    SELECT band, grain, label, '', 'maximum', best, n, NULL FROM cells WHERE label IN ('renewed', 'all renewed')
    UNION ALL
    SELECT band, grain, label, reason, basis, r.k, IF(basis = 'within', c.k, c.n), support
    FROM causes r JOIN cells c USING (band, label) CROSS JOIN (VALUES ('overall'), ('within')) b(basis)
    WHERE grain = 'subscription'
), proportions AS (
    SELECT *, k / nullif(n, 0) AS p, power(1.959963984540054, 2) AS q FROM fractions
), limits AS (
    SELECT *, (2 * k + q) / (2 * (n + q)) AS middle,
        sqrt(q * (q + 4 * k * (1 - p))) / (2 * (n + q)) AS radius
    FROM proportions
)
SELECT band, grain, label, reason, basis, k, n, support, p,
    CASE WHEN n > 0 AND basis NOT IN ('minimum', 'maximum') THEN greatest(0, middle - radius) END,
    CASE WHEN n > 0 AND basis NOT IN ('minimum', 'maximum') THEN least(1, middle + radius) END
FROM limits ORDER BY ALL
