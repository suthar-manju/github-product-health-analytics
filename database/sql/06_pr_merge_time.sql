WITH base AS (
    SELECT * FROM pull_requests WHERE is_bot_author = 0
),
merged_ranked AS (
    SELECT repo, days_to_merge AS d,
           ROW_NUMBER() OVER (PARTITION BY repo ORDER BY days_to_merge) AS rn,
           COUNT(*)     OVER (PARTITION BY repo)                        AS n
    FROM base
    WHERE merged = 1
),
merge_stats AS (
    SELECT repo,
           AVG(CASE WHEN rn IN ((n + 1) / 2, (n + 2) / 2) THEN d END) AS median_days_to_merge,
           MIN(CASE WHEN rn >= 0.9 * n THEN d END)                    AS p90_days_to_merge
    FROM merged_ranked
    GROUP BY repo
),
totals AS (
    SELECT repo, COUNT(*) AS prs, SUM(merged) AS merged_prs,
           ROUND(100.0 * SUM(merged) / COUNT(*), 1) AS pct_merged
    FROM base
    GROUP BY repo
)
SELECT t.repo, t.prs, t.merged_prs, t.pct_merged,
       ROUND(m.median_days_to_merge, 2) AS median_days_to_merge,
       ROUND(m.p90_days_to_merge, 1)    AS p90_days_to_merge
FROM totals t
JOIN merge_stats m ON m.repo = t.repo
ORDER BY t.repo
