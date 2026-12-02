WITH base AS (
    SELECT * FROM issues WHERE is_bot_author = 0
),
responded AS (
    SELECT repo, first_response_hours AS hrs,
           ROW_NUMBER() OVER (PARTITION BY repo ORDER BY first_response_hours) AS rn,
           COUNT(*)     OVER (PARTITION BY repo)                                AS n
    FROM base
    WHERE first_response_hours IS NOT NULL
),
stats AS (
    SELECT repo,
           MAX(n)                                               AS responded_issues,
           AVG(CASE WHEN rn IN ((n + 1) / 2, (n + 2) / 2) THEN hrs END) AS median_hours,
           MIN(CASE WHEN rn >= 0.9 * n THEN hrs END)            AS p90_hours
    FROM responded
    GROUP BY repo
),
share AS (
    SELECT repo,
           ROUND(100.0 * SUM(first_response_hours <= 48) / COUNT(*), 1) AS pct_responded_within_48h
    FROM base
    GROUP BY repo
)
SELECT s.repo, s.responded_issues,
       ROUND(s.median_hours, 1) AS median_hours,
       ROUND(s.p90_hours, 1)    AS p90_hours,
       sh.pct_responded_within_48h
FROM stats s
JOIN share sh ON sh.repo = s.repo
ORDER BY s.repo
