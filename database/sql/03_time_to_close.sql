WITH base AS (
    SELECT * FROM issues WHERE is_bot_author = 0
),
closed_ranked AS (
    SELECT repo, days_to_close AS d,
           ROW_NUMBER() OVER (PARTITION BY repo ORDER BY days_to_close) AS rn,
           COUNT(*)     OVER (PARTITION BY repo)                        AS n
    FROM base
    WHERE days_to_close IS NOT NULL
),
closed_stats AS (
    SELECT repo,
           MAX(n) AS closed_issues,
           AVG(CASE WHEN rn IN ((n + 1) / 2, (n + 2) / 2) THEN d END) AS median_days_to_close,
           MIN(CASE WHEN rn >= 0.9 * n THEN d END)                    AS p90_days_to_close
    FROM closed_ranked
    GROUP BY repo
),
horizon AS (
    SELECT repo, COUNT(*) AS issues,
           ROUND(100.0 * SUM(days_to_close <= 7)  / COUNT(*), 1) AS pct_closed_7d,
           ROUND(100.0 * SUM(days_to_close <= 30) / COUNT(*), 1) AS pct_closed_30d,
           ROUND(100.0 * SUM(days_to_close <= 90) / COUNT(*), 1) AS pct_closed_90d
    FROM base
    WHERE followup_days >= 90
    GROUP BY repo
)
SELECT c.repo, h.issues, c.closed_issues,
       ROUND(c.median_days_to_close, 2) AS median_days_to_close,
       ROUND(c.p90_days_to_close, 1)    AS p90_days_to_close,
       h.pct_closed_7d, h.pct_closed_30d, h.pct_closed_90d
FROM closed_stats c
JOIN horizon h ON h.repo = c.repo
ORDER BY c.repo
