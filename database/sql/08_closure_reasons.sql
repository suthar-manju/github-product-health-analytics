SELECT repo,
       SUM(is_closed)                       AS closed,
       SUM(state_reason = 'completed')      AS completed,
       SUM(state_reason = 'not_planned')    AS not_planned,
       SUM(is_closed = 1 AND (state_reason IS NULL OR state_reason NOT IN ('completed', 'not_planned'))) AS other_or_unknown,
       ROUND(100.0 * SUM(state_reason = 'not_planned') / NULLIF(SUM(is_closed), 0), 1) AS pct_closed_as_not_planned
FROM issues
WHERE is_bot_author = 0
GROUP BY repo
ORDER BY repo
