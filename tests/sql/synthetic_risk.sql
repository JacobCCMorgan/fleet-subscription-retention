-- Independent ten-day ledger. A blank event means follow-up ended.
WITH raw(term, firm, first_day, last_day, outcome) AS (
    VALUES ('a','cyan',1,1,'return'), ('b','indigo',1,4,'proxy'),
           ('c','plum',1,6,'retirement'), ('d','lime',1,8,'return'),
           ('e','teal',1,10,NULL), ('f','gold',1,10,NULL),
           ('g','mint',1,10,NULL), ('h','coral',1,10,NULL),
           ('i','navy',1,10,NULL), ('j','cyan',1,2,NULL),
           ('j','cyan',6,10,NULL)
), totals AS (
    SELECT count(DISTINCT term) AS cohort, count(DISTINCT firm) AS firms,
           count(*) FILTER (WHERE outcome = 'return') AS observed,
           count(*) FILTER (WHERE outcome IN ('return','proxy')) AS ordinary,
           count(*) FILTER (WHERE outcome = 'proxy') AS proxies,
           count(DISTINCT term) FILTER (
               WHERE last_day = 10 OR outcome IN ('return','proxy')) AS coverage
    FROM raw
), daily AS (
    SELECT mode, t, count(*) AS n, count(DISTINCT firm) AS companies,
           count(*) FILTER (WHERE last_day = t AND (
               outcome = 'return' OR (outcome = 'proxy' AND mode <> 'INDEPENDENT')
               OR (outcome = 'retirement' AND mode IN ('EARLY','LATE'))
           )) AS events
    FROM raw
    CROSS JOIN range(1, 11) AS calendar(t)
    CROSS JOIN (VALUES ('MAIN'), ('INDEPENDENT'), ('EARLY'), ('LATE')) AS modes(mode)
    WHERE t BETWEEN first_day AND last_day
      AND NOT (mode = 'INDEPENDENT' AND term = 'b' AND t > 3)
    GROUP BY mode, t
)
SELECT mode, t, n, companies, events,
       product((n - events)::DOUBLE / n) OVER (PARTITION BY mode ORDER BY t) AS survival,
       cohort, firms, observed, ordinary, proxies, coverage
FROM daily CROSS JOIN totals ORDER BY mode, t
