WITH stable AS (
    SELECT repo, published_at FROM releases WHERE prerelease = 0
),
gaps AS (
    SELECT repo, published_at,
           julianday(published_at)
             - julianday(LAG(published_at) OVER (PARTITION BY repo ORDER BY published_at)) AS gap_days
    FROM stable
),
in_window AS (
    SELECT * FROM gaps
    WHERE published_at >= '2023-01-01' AND published_at < '2026-01-01'
),
ranked AS (
    SELECT repo, gap_days,
           ROW_NUMBER() OVER (PARTITION BY repo ORDER BY gap_days) AS rn,
           COUNT(*)     OVER (PARTITION BY repo)                   AS n
    FROM in_window
    WHERE gap_days IS NOT NULL
),
cadence AS (
    SELECT repo, MAX(n) AS gaps_measured,
           ROUND(AVG(CASE WHEN rn IN ((n + 1) / 2, (n + 2) / 2) THEN gap_days END), 1) AS median_gap_days
    FROM ranked
    GROUP BY repo
),
counts AS (
    SELECT repo, COUNT(*) AS stable_releases_in_window,
           ROUND(COUNT(*) / 3.0, 1) AS releases_per_year
    FROM in_window
    GROUP BY repo
)
SELECT c.repo, c.stable_releases_in_window, c.releases_per_year,
       ca.gaps_measured, ca.median_gap_days
FROM counts c
JOIN cadence ca ON ca.repo = c.repo
ORDER BY c.repo
