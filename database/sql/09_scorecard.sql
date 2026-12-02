WITH base AS (
    SELECT * FROM issues WHERE is_bot_author = 0
),
funnel AS (
    SELECT repo,
           COUNT(*)                                                        AS issues,
           SUM(CASE WHEN state = 'open' THEN 1 ELSE 0 END)                 AS open_issues,
           ROUND(100.0 * SUM(first_response_at IS NOT NULL) / COUNT(*), 1) AS pct_responded,
           ROUND(100.0 * SUM(is_closed) / COUNT(*), 1)                     AS pct_closed,
           ROUND(100.0 * SUM(days_to_close <= 90) / COUNT(*), 1)           AS pct_closed_90d,
           ROUND(1.0 * SUM(issue_type = 'Bug') / NULLIF(SUM(issue_type = 'Feature'), 0), 2) AS bug_to_feature
    FROM base
    GROUP BY repo
),
r_resp AS (
    SELECT repo, first_response_hours AS v,
           ROW_NUMBER() OVER (PARTITION BY repo ORDER BY first_response_hours) AS rn,
           COUNT(*) OVER (PARTITION BY repo) AS n
    FROM base WHERE first_response_hours IS NOT NULL
),
resp AS (
    SELECT repo, ROUND(AVG(CASE WHEN rn IN ((n + 1) / 2, (n + 2) / 2) THEN v END), 1) AS median_first_response_hours
    FROM r_resp GROUP BY repo
),
r_close AS (
    SELECT repo, days_to_close AS v,
           ROW_NUMBER() OVER (PARTITION BY repo ORDER BY days_to_close) AS rn,
           COUNT(*) OVER (PARTITION BY repo) AS n
    FROM base WHERE days_to_close IS NOT NULL
),
closing AS (
    SELECT repo, ROUND(AVG(CASE WHEN rn IN ((n + 1) / 2, (n + 2) / 2) THEN v END), 2) AS median_days_to_close
    FROM r_close GROUP BY repo
),
r_age AS (
    SELECT repo, backlog_age_days AS v,
           ROW_NUMBER() OVER (PARTITION BY repo ORDER BY backlog_age_days) AS rn,
           COUNT(*) OVER (PARTITION BY repo) AS n
    FROM base WHERE state = 'open'
),
age AS (
    SELECT repo, ROUND(AVG(CASE WHEN rn IN ((n + 1) / 2, (n + 2) / 2) THEN v END), 0) AS median_backlog_age_days
    FROM r_age GROUP BY repo
),
r_pr AS (
    SELECT repo, days_to_merge AS v,
           ROW_NUMBER() OVER (PARTITION BY repo ORDER BY days_to_merge) AS rn,
           COUNT(*) OVER (PARTITION BY repo) AS n
    FROM pull_requests WHERE is_bot_author = 0 AND merged = 1
),
pr AS (
    SELECT repo, ROUND(AVG(CASE WHEN rn IN ((n + 1) / 2, (n + 2) / 2) THEN v END), 2) AS median_days_to_merge
    FROM r_pr GROUP BY repo
),
stable AS (
    SELECT repo, published_at FROM releases WHERE prerelease = 0
),
gaps AS (
    SELECT repo, published_at,
           julianday(published_at)
             - julianday(LAG(published_at) OVER (PARTITION BY repo ORDER BY published_at)) AS gap_days
    FROM stable
),
in_window AS (
    SELECT * FROM gaps WHERE published_at >= '2023-01-01' AND published_at < '2026-01-01'
),
rel_count AS (
    SELECT repo, ROUND(COUNT(*) / 3.0, 1) AS releases_per_year
    FROM in_window GROUP BY repo
),
r_rel AS (
    SELECT repo, gap_days AS v,
           ROW_NUMBER() OVER (PARTITION BY repo ORDER BY gap_days) AS rn,
           COUNT(*) OVER (PARTITION BY repo) AS n
    FROM in_window WHERE gap_days IS NOT NULL
),
rel AS (
    SELECT repo, ROUND(AVG(CASE WHEN rn IN ((n + 1) / 2, (n + 2) / 2) THEN v END), 1) AS median_release_gap_days
    FROM r_rel GROUP BY repo
)
SELECT f.repo, f.issues, f.open_issues, f.pct_responded,
       resp.median_first_response_hours,
       closing.median_days_to_close, f.pct_closed, f.pct_closed_90d,
       age.median_backlog_age_days, f.bug_to_feature,
       pr.median_days_to_merge,
       rel_count.releases_per_year, rel.median_release_gap_days
FROM funnel f
LEFT JOIN resp      ON resp.repo      = f.repo
LEFT JOIN closing   ON closing.repo   = f.repo
LEFT JOIN age       ON age.repo       = f.repo
LEFT JOIN pr        ON pr.repo        = f.repo
LEFT JOIN rel_count ON rel_count.repo = f.repo
LEFT JOIN rel       ON rel.repo       = f.repo
ORDER BY f.repo
