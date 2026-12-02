WITH base AS (
    SELECT * FROM issues WHERE is_bot_author = 0
),
funnel AS (
    SELECT repo,
           COUNT(*)                                                       AS opened,
           SUM(first_response_at IS NOT NULL)                             AS got_first_response,
           SUM(is_closed)                                                 AS closed,
           SUM(is_closed = 1 AND first_response_at IS NULL)               AS closed_without_response
    FROM base
    GROUP BY repo
)
SELECT repo, opened, got_first_response,
       ROUND(100.0 * got_first_response / opened, 1) AS pct_responded,
       closed,
       ROUND(100.0 * closed / opened, 1)             AS pct_closed,
       closed_without_response
FROM funnel
ORDER BY repo
