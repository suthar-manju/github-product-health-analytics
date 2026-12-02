WITH open_issues AS (
    SELECT repo, backlog_age_days AS age,
           ROW_NUMBER() OVER (PARTITION BY repo ORDER BY backlog_age_days) AS rn,
           COUNT(*)     OVER (PARTITION BY repo)                           AS n
    FROM issues
    WHERE is_bot_author = 0 AND state = 'open'
),
age_stats AS (
    SELECT repo,
           MAX(n) AS open_issues,
           ROUND(AVG(CASE WHEN rn IN ((n + 1) / 2, (n + 2) / 2) THEN age END), 0) AS median_age_days,
           ROUND(MIN(CASE WHEN rn >= 0.9 * n THEN age END), 0)                    AS p90_age_days,
           ROUND(MAX(age), 0)                                                     AS oldest_days
    FROM open_issues
    GROUP BY repo
),
buckets AS (
    SELECT repo,
           SUM(backlog_age_days < 30)                                   AS under_30d,
           SUM(backlog_age_days >= 30  AND backlog_age_days < 90)       AS d30_to_90,
           SUM(backlog_age_days >= 90  AND backlog_age_days < 365)      AS d90_to_365,
           SUM(backlog_age_days >= 365)                                 AS over_365d
    FROM issues
    WHERE is_bot_author = 0 AND state = 'open'
    GROUP BY repo
),
totals AS (
    SELECT repo, COUNT(*) AS issues_in_window
    FROM issues
    WHERE is_bot_author = 0
    GROUP BY repo
)
SELECT a.repo, t.issues_in_window, a.open_issues,
       ROUND(100.0 * a.open_issues / t.issues_in_window, 1) AS pct_still_open,
       a.median_age_days, a.p90_age_days, a.oldest_days,
       b.under_30d, b.d30_to_90, b.d90_to_365, b.over_365d
FROM age_stats a
JOIN buckets b ON b.repo = a.repo
JOIN totals  t ON t.repo = a.repo
ORDER BY a.repo
