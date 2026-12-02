WITH counts AS (
    SELECT repo,
           SUM(issue_type = 'Bug')     AS bugs,
           SUM(issue_type = 'Feature') AS features,
           SUM(issue_type = 'Other')   AS other,
           COUNT(*)                    AS total
    FROM issues
    WHERE is_bot_author = 0
    GROUP BY repo
)
SELECT repo, bugs, features, other,
       ROUND(1.0 * bugs / NULLIF(features, 0), 2)  AS bug_to_feature_ratio,
       ROUND(100.0 * (bugs + features) / total, 1) AS pct_labelled_bug_or_feature
FROM counts
ORDER BY repo
