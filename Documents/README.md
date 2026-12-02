# Product Health and Backlog Analytics from the GitHub API

An independent analysis of public data. It is not affiliated with, endorsed by, or based on work with the numpy, pandas or scikit-learn teams.

## Question
Which of three comparable open-source projects (numpy, pandas, scikit-learn) keeps a healthier issue and pull request backlog, and what is known at the moment an issue is opened that goes with slow closure?

## Data
- GitHub REST API, pulled on 2026-11-30
- Issues, pull requests, comments and releases created 2023-01-01 to 2025-12-31, bots excluded
- 8,981 issues, 18,351 pull requests (after excluding bots), 43,996 comments

## What is in this repository
- Notebooks: numbered notebooks 00 to 09, one per phase (extract, ETL, SQL KPIs, statistics, ML baseline, Excel, dashboard, data dictionary, final check) plus the scripts they write
- data_clean: KPI tables, statistics tables and model outputs as CSV
- Reports: Excel scorecard and charts
- Dashboard: interactive Plotly dashboard (open the HTML file in a browser)
- Documents: Word report, PowerPoint review, data dictionary, findings notes, validation log

## Method
- Repeatable ETL into SQLite with a validation log
- SQL with common table expressions and window functions
- Medians, outlier flagging, Kruskal-Wallis, Mann-Whitney with Bonferroni correction, chi-square, with effect sizes
- Logistic regression baseline (time-based split, creation-time features only, shuffled-label leakage check)

## Main findings (observational, not causal)
- No repository wins every measure
- Median first response: numpy 4.9 h, pandas 11.4 h, scikit-learn 13.6 h
- Closed within 90 days: numpy 67.0%, pandas 55.8%, scikit-learn 68.3%
- pandas is slower on the typical issue but has the smallest share still open (11.8%)
- Median PR merge time without backports: numpy 0.43 d, pandas 1.08 d, scikit-learn 1.95 d
- The ML baseline is weak (AUC 0.639); it explains associations and is not a production predictor

## Limits
The comparison is observational and cannot show why the projects differ. See Documents/data_dictionary.xlsx (Known limits sheet) for the full list.

## Rebuilding
This needs your own GitHub token in a local file named .env (never uploaded). Paths in the notebooks are Windows paths starting with C:\Product Health and Backlog Analytics from the GitHub API, so change the BASE path if you move the project. Run the notebooks in number order.