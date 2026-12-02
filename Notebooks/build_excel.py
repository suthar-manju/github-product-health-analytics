# Project 4: Excel summary view (reads the cleaned results and writes one .xlsx file)
import os, sqlite3
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.formatting.rule import FormulaRule
from openpyxl.chart import BarChart, Reference
from openpyxl.chart.label import DataLabelList

BASE = r"C:\Product Health and Backlog Analytics from the GitHub API"
CLEAN = os.path.join(BASE, "data_clean")
DOCS = os.path.join(BASE, "Documents")
DB_PATH = os.path.join(BASE, "database", "github_health.db")
OUT = os.path.join(BASE, "Reports", "github_health_summary.xlsx")

SHORT = {"pandas-dev/pandas": "pandas", "numpy/numpy": "numpy", "scikit-learn/scikit-learn": "scikit-learn"}
REPOS = ["numpy", "pandas", "scikit-learn"]
COLORS = {"numpy": "2E75B6", "pandas": "ED7D31", "scikit-learn": "70AD47"}


def read(name):
    return pd.read_csv(os.path.join(CLEAN, name + ".csv"))


def by_repo(df):
    d = df.copy()
    d["repo"] = d["repo"].map(SHORT)
    return d.set_index("repo").loc[REPOS]


def v_label(v):
    return "negligible" if v < 0.1 else "small" if v < 0.3 else "medium" if v < 0.5 else "large"


# ---------------------------------------------------------------- load results
sc = by_repo(read("kpi_09_scorecard"))
fun = by_repo(read("kpi_01_funnel"))
clo = by_repo(read("kpi_08_closure_reasons"))
frs = by_repo(read("kpi_02_first_response"))
ttc = by_repo(read("kpi_03_time_to_close"))
bkl = by_repo(read("kpi_04_backlog_age"))
bfr = by_repo(read("kpi_05_bug_feature"))
prm = by_repo(read("kpi_06_pr_merge_time"))
rel = by_repo(read("kpi_07_release_cadence"))
kw = read("stats_kruskal")
pw = read("stats_pairwise")
pr_prop = read("stats_proportions")
pr_prop["effect"] = pr_prop["cramers_v"].apply(v_label)          # correct Cramer's V labels
pr_prop_pw = read("stats_proportions_pairwise")
ml = read("ml_model_comparison")
coef = read("ml_coefficients")

extraction = "unknown"
try:
    with open(os.path.join(DOCS, "extraction_log.txt"), encoding="utf-8") as f:
        extraction = f.readline().split(":", 1)[1].strip()
except Exception:
    pass

# PR merge time without backport PRs (computed from the database)
con = sqlite3.connect(DB_PATH)
prs = pd.read_sql("SELECT repo, title, merged, days_to_merge FROM pull_requests WHERE is_bot_author = 0", con)
con.close()
prs["repo"] = prs["repo"].map(SHORT)
prs["backport"] = prs["title"].str.contains("backport", case=False, na=False)
pr_nb = prs[~prs["backport"]]
backport = pd.DataFrame({
    "prs": prs.groupby("repo").size(),
    "backport_prs": prs.groupby("repo")["backport"].sum(),
    "median_days_all": prs[prs["merged"] == 1].groupby("repo")["days_to_merge"].median(),
    "median_days_excl_backports": pr_nb[pr_nb["merged"] == 1].groupby("repo")["days_to_merge"].median(),
    "pct_merged_excl_backports": pr_nb.groupby("repo")["merged"].mean(),
}).loc[REPOS]
backport["pct_backport"] = backport["backport_prs"] / backport["prs"]

# ---------------------------------------------------------------- styles
F = "Arial"
f_norm = Font(name=F, size=10)
f_bold = Font(name=F, size=10, bold=True)
f_head = Font(name=F, size=10, bold=True, color="FFFFFF")
f_title = Font(name=F, size=15, bold=True, color="1F3864")
f_sub = Font(name=F, size=10, italic=True, color="595959")
f_sect = Font(name=F, size=12, bold=True, color="1F3864")
fill_head = PatternFill("solid", start_color="1F3864")
fill_band = PatternFill("solid", start_color="F2F2F2")
fill_best = PatternFill("solid", start_color="C6EFCE")
thin = Side(style="thin", color="BFBFBF")
border = Border(left=thin, right=thin, top=thin, bottom=thin)
wrap = Alignment(wrap_text=True, vertical="center")
center = Alignment(horizontal="center", vertical="center", wrap_text=True)

wb = Workbook()
wb.calculation.fullCalcOnLoad = True


def widths(ws, spec):
    for col, w in spec.items():
        ws.column_dimensions[col].width = w


def title(ws, text, sub=None):
    ws["A1"] = text
    ws["A1"].font = f_title
    if sub:
        ws["A2"] = sub
        ws["A2"].font = f_sub
    ws.sheet_view.showGridLines = False


def head_row(ws, r, labels, c0=1):
    for i, lab in enumerate(labels):
        c = ws.cell(row=r, column=c0 + i, value=lab)
        c.font, c.fill, c.alignment, c.border = f_head, fill_head, center, border
    ws.row_dimensions[r].height = 32


def put(ws, r, c, v, fmt=None, bold=False, align=None):
    if pd.isna(v):
        v = None
    cell = ws.cell(row=r, column=c, value=v)
    cell.font = f_bold if bold else f_norm
    cell.border = border
    if fmt:
        cell.number_format = fmt
    cell.alignment = align if align else Alignment(vertical="center")
    return cell


def section(ws, r, text, note=None):
    ws.cell(row=r, column=1, value=text).font = f_sect
    if note:
        ws.cell(row=r + 1, column=1, value=note).font = f_sub
        return r + 2
    return r + 1


def table(ws, r, df, headers, fmts=None, pct=(), index_name="Repo"):
    """Write a DataFrame (repo index + columns). Returns first free row."""
    fmts = fmts or {}
    cols = list(df.columns)
    head_row(ws, r, [index_name] + headers)
    for i, (idx, row) in enumerate(df.iterrows(), start=1):
        put(ws, r + i, 1, idx, bold=True)
        for j, col in enumerate(cols, start=2):
            v = row[col]
            is_int = pd.api.types.is_integer_dtype(df[col])
            if is_int and not pd.isna(v):
                v = int(v)
            if col in pct and not pd.isna(v):
                v = v / 100.0
                fmt = "0.0%"
            else:
                fmt = fmts.get(col, "#,##0" if is_int else "#,##0.00")
            put(ws, r + i, j, v, fmt)
    return r + len(df) + 2


def plain_table(ws, r, df, headers, fmts=None):
    """Write a DataFrame without an index column."""
    fmts = fmts or {}
    head_row(ws, r, headers)
    for i, row in enumerate(df.itertuples(index=False), start=1):
        for j, (col, v) in enumerate(zip(df.columns, row), start=1):
            fmt = fmts.get(col, "#,##0.00" if isinstance(v, float) else None)
            mid = Alignment(horizontal="center", vertical="center") if (isinstance(v, str) and j > 1 and len(v) < 22) else None
            put(ws, r + i, j, v, fmt, align=mid)
    return r + len(df) + 2


def style_chart(ch, ttl, ytitle=None, pct=False):
    ch.title = ttl
    ch.title.overlay = False
    ch.roundedCorners = False
    ch.legend.position = "b"
    ch.legend.overlay = False
    ch.x_axis.delete = False
    ch.y_axis.delete = False
    if ytitle:
        ch.y_axis.title = ytitle
        ch.y_axis.title.overlay = False
    if pct:
        ch.y_axis.number_format = "0%"
        ch.y_axis.scaling.min = 0
        ch.y_axis.scaling.max = 1
    else:
        ch.y_axis.scaling.min = 0
    for s, name in zip(ch.series, REPOS):
        s.graphicalProperties.solidFill = COLORS[name]
        s.graphicalProperties.line.solidFill = COLORS[name]
    ch.dataLabels = DataLabelList()
    ch.dataLabels.showVal = True
    ch.dataLabels.showSerName = False
    ch.dataLabels.showCatName = False
    ch.dataLabels.showLegendKey = False
    ch.height, ch.width = 8.5, 15


# ================================================================ Summary
ws = wb.active
ws.title = "Summary"
title(ws, "Product Health Scorecard: numpy vs pandas vs scikit-learn",
      f"Issues and pull requests created 2023-01-01 to 2025-12-31, bots excluded. Data extracted {extraction}. "
      "Observational comparison, not causal.")
HDR = 4
head_row(ws, HDR, ["KPI", "What it measures", "numpy", "pandas", "scikit-learn",
                   "Better is", "Best on this KPI", "Gap, best to worst"])

LOW, HIGH, NONE = "Lower is better", "Higher is better", "n/a"
spec = [
    # label, meaning, {repo: value}, number format, direction, is_percent
    ("Issues opened (n)", "Human-authored issues created in the window", sc["issues"], "#,##0", NONE, False),
    ("Issues still open (n)", "Of those, still open at the extraction date", sc["open_issues"], "#,##0", NONE, False),
    ("Issues with a first human response", "Share of issues that got a comment from a human other than the author", sc["pct_responded"] / 100, "0.0%", HIGH, True),
    ("Median first response (hours)", "Typical wait for that first reply, issues that got one", sc["median_first_response_hours"], "#,##0.0", LOW, False),
    ("Median time to close (days)", "Typical time to close, closed issues only", sc["median_days_to_close"], "#,##0.0", LOW, False),
    ("Issues closed (all)", "Share of all issues that are closed", sc["pct_closed"] / 100, "0.0%", HIGH, True),
    ("Issues closed within 90 days", "Share of ALL issues closed within 90 days (fairer than the median)", sc["pct_closed_90d"] / 100, "0.0%", HIGH, True),
    ("Median age of open issues (days)", "How old the open backlog is", sc["median_backlog_age_days"], "#,##0", LOW, False),
    ("Bug-to-feature ratio", "Bug-labelled issues per feature-labelled issue (reflects labelling habits)", sc["bug_to_feature"], "0.00", NONE, False),
    ("Median PR merge time (days)", "Typical time from opening to merge, merged PRs", sc["median_days_to_merge"], "#,##0.00", LOW, False),
    ("Median PR merge time, no backports (days)", "Same, with 'backport' pull requests removed", backport["median_days_excl_backports"], "#,##0.00", LOW, False),
    ("PRs merged, no backports", "Share of pull requests that were merged (backports removed)", backport["pct_merged_excl_backports"], "0.0%", HIGH, True),
    ("Stable releases per year", "Non-pre-release versions published per year", sc["releases_per_year"], "#,##0.0", NONE, False),
    ("Median days between stable releases", "Release cadence", sc["median_release_gap_days"], "#,##0.0", NONE, False),
]
rowof = {}
for i, (lab, meaning, vals, fmt, direction, is_pct) in enumerate(spec):
    r = HDR + 1 + i
    rowof[lab] = r
    put(ws, r, 1, lab, bold=True, align=wrap)
    put(ws, r, 2, meaning, align=wrap)
    for j, repo in enumerate(REPOS):
        put(ws, r, 3 + j, float(vals[repo]), fmt)
    put(ws, r, 6, direction, align=center)
    if direction == LOW:
        best = f"=INDEX($C${HDR}:$E${HDR},MATCH(MIN(C{r}:E{r}),C{r}:E{r},0))"
    elif direction == HIGH:
        best = f"=INDEX($C${HDR}:$E${HDR},MATCH(MAX(C{r}:E{r}),C{r}:E{r},0))"
    else:
        best = "-"
    put(ws, r, 7, best, align=center)
    if direction == NONE:
        put(ws, r, 8, "-", align=center)
    elif is_pct:
        put(ws, r, 8, f"=(MAX(C{r}:E{r})-MIN(C{r}:E{r}))*100", '0.0" pts"')
    else:
        put(ws, r, 8, f"=MAX(C{r}:E{r})-MIN(C{r}:E{r})", fmt)
    if direction == LOW:
        ws.conditional_formatting.add(f"C{r}:E{r}", FormulaRule(formula=[f"C{r}=MIN($C{r}:$E{r})"], fill=fill_best))
    elif direction == HIGH:
        ws.conditional_formatting.add(f"C{r}:E{r}", FormulaRule(formula=[f"C{r}=MAX($C{r}:$E{r})"], fill=fill_best))
    if i % 2 == 1:
        for c in (1, 2):
            ws.cell(row=r, column=c).fill = fill_band
    ws.row_dimensions[r].height = 30
last = HDR + len(spec)
ws.freeze_panes = ws.cell(row=HDR + 1, column=3)

r = last + 2
ws.cell(row=r, column=1, value="How to read this page").font = f_sect
notes = [
    "Green marks the best value on that one KPI. It is not an overall ranking: no repository wins every row.",
    "'Median time to close' only counts issues that were closed, so it flatters a repository with many stale open issues. "
    "Use 'Issues closed within 90 days', which counts every issue.",
    "Backport pull requests merge within hours and make up a large share of one repository's PRs, so the no-backport rows are the fairer PR comparison.",
    "The Statistics sheet shows which differences are statistically real and how big they are. Most are small.",
    "This is an observational comparison of public data. Differences cannot be attributed to causes such as team size or process. "
    "I have not worked with these teams.",
]
for k, t in enumerate(notes, start=1):
    c = ws.cell(row=r + k, column=1, value=f"{k}. {t}")
    c.font, c.alignment = f_norm, Alignment(wrap_text=True, vertical="top")
    ws.merge_cells(start_row=r + k, start_column=1, end_row=r + k, end_column=8)
    ws.row_dimensions[r + k].height = 30
widths(ws, {"A": 44, "B": 62, "C": 13, "D": 13, "E": 14, "F": 16, "G": 18, "H": 17})

# ================================================================ Charts (data linked to Summary)
wc = wb.create_sheet("Charts")
title(wc, "Charts", "Every number here is linked to the Summary sheet.")


def block(ws_c, r0, heading, items):
    """items = [(label, summary row)] -> linked table, returns (header_row, last_row)."""
    ws_c.cell(row=r0, column=1, value=heading).font = f_bold
    head_row(ws_c, r0 + 1, ["Metric"] + REPOS)
    for i, (lab, srow) in enumerate(items, start=1):
        put(ws_c, r0 + 1 + i, 1, lab, bold=True)
        for j in range(3):
            col = "CDE"[j]
            fmt = wb["Summary"].cell(row=srow, column=3 + j).number_format
            put(ws_c, r0 + 1 + i, 2 + j, f"=Summary!{col}{srow}", fmt)
    return r0 + 1, r0 + 1 + len(items)


def bar(ws_c, hdr, last, anchor, ttl, ytitle=None, pct=False):
    ch = BarChart()
    ch.type = "col"
    data = Reference(ws_c, min_col=2, max_col=4, min_row=hdr, max_row=last)
    cats = Reference(ws_c, min_col=1, min_row=hdr + 1, max_row=last)
    ch.add_data(data, titles_from_data=True)
    ch.set_categories(cats)
    style_chart(ch, ttl, ytitle, pct)
    ws_c.add_chart(ch, anchor)


h1, l1 = block(wc, 4, "Share of issues and PRs",
               [("Issues with a first response", rowof["Issues with a first human response"]),
                ("Issues closed within 90 days", rowof["Issues closed within 90 days"]),
                ("PRs merged (no backports)", rowof["PRs merged, no backports"])])
h2, l2 = block(wc, 11, "Median days",
               [("Time to close (closed issues)", rowof["Median time to close (days)"]),
                ("PR merge time (no backports)", rowof["Median PR merge time, no backports (days)"])])
h3, l3 = block(wc, 17, "Median hours",
               [("First response", rowof["Median first response (hours)"])])
h4, l4 = block(wc, 22, "Median days",
               [("Age of open issues", rowof["Median age of open issues (days)"])])
widths(wc, {"A": 34, "B": 13, "C": 13, "D": 14})
bar(wc, h1, l1, "G4", "Share of issues and PRs by outcome", pct=True)
bar(wc, h2, l2, "G22", "Median days to close an issue / merge a PR", "Days")
bar(wc, h3, l3, "Q4", "Median wait for a first human response", "Hours")
bar(wc, h4, l4, "Q22", "Median age of open issues", "Days")

# ================================================================ Funnel
wf = wb.create_sheet("Funnel")
title(wf, "Issue funnel: opened, first response, closed",
      "Stages are not a strict sequence: an issue can be closed without any human comment.")
head_row(wf, 4, ["Repo", "Opened", "Got a first response", "Closed", "Closed without a response",
                 "% responded", "% closed", "% closed without a response"])
for i, repo in enumerate(REPOS, start=1):
    r = 4 + i
    put(wf, r, 1, repo, bold=True)
    put(wf, r, 2, int(fun.loc[repo, "opened"]), "#,##0")
    put(wf, r, 3, int(fun.loc[repo, "got_first_response"]), "#,##0")
    put(wf, r, 4, int(fun.loc[repo, "closed"]), "#,##0")
    put(wf, r, 5, int(fun.loc[repo, "closed_without_response"]), "#,##0")
    put(wf, r, 6, f"=C{r}/B{r}", "0.0%")
    put(wf, r, 7, f"=D{r}/B{r}", "0.0%")
    put(wf, r, 8, f"=E{r}/D{r}", "0.0%")
r = 10
r = section(wf, r, "How issues were closed",
            "A fast close rate built on 'not planned' closures is not the same as resolving problems.")
head_row(wf, r, ["Repo", "Closed", "Completed", "Not planned", "Other or unknown", "% closed as not planned"])
for i, repo in enumerate(REPOS, start=1):
    rr = r + i
    put(wf, rr, 1, repo, bold=True)
    put(wf, rr, 2, int(clo.loc[repo, "closed"]), "#,##0")
    put(wf, rr, 3, int(clo.loc[repo, "completed"]), "#,##0")
    put(wf, rr, 4, int(clo.loc[repo, "not_planned"]), "#,##0")
    put(wf, rr, 5, int(clo.loc[repo, "other_or_unknown"]), "#,##0")
    put(wf, rr, 6, f"=D{rr}/B{rr}", "0.0%")
widths(wf, {"A": 16, "B": 14, "C": 18, "D": 14, "E": 20, "F": 16, "G": 14, "H": 22})
ch = BarChart()
ch.type = "col"
# series = repos (rows 5-7), categories = stages
for i, repo in enumerate(REPOS, start=1):
    ref = Reference(wf, min_col=1, max_col=4, min_row=4 + i, max_row=4 + i)
    ch.add_data(ref, from_rows=True, titles_from_data=True)
ch.set_categories(Reference(wf, min_col=2, max_col=4, min_row=4, max_row=4))
style_chart(ch, "Issue funnel by repository", "Issues")
wf.add_chart(ch, "A18")

# ================================================================ Times
wt = wb.create_sheet("Times")
title(wt, "Detailed KPI tables", "Medians and 90th percentiles, not means. Source: SQL queries in database/sql.")
r = 4
r = section(wt, r, "First response (hours)")
d = frs[["responded_issues", "median_hours", "p90_hours", "pct_responded_within_48h"]]
r = table(wt, r, d, ["Issues that got a response", "Median hours", "90th percentile hours", "% of ALL issues answered within 48 hours"],
          {"median_hours": "#,##0.0", "p90_hours": "#,##0.0"}, pct=("pct_responded_within_48h",))
r = section(wt, r, "Time to close (days)")
d = ttc[["closed_issues", "median_days_to_close", "p90_days_to_close", "pct_closed_7d", "pct_closed_30d", "pct_closed_90d"]]
r = table(wt, r, d, ["Closed issues", "Median days (closed only)", "90th percentile days", "% of all closed within 7 days",
                     "% within 30 days", "% within 90 days"],
          {"median_days_to_close": "#,##0.0", "p90_days_to_close": "#,##0.0"},
          pct=("pct_closed_7d", "pct_closed_30d", "pct_closed_90d"))
r = section(wt, r, "Backlog: open issues created in 2023-2025",
            "Open issues created before 2023 are not in this dataset, so these counts are smaller than the totals shown on GitHub.")
d = bkl[["issues_in_window", "open_issues", "pct_still_open", "median_age_days", "p90_age_days", "oldest_days",
         "under_30d", "d30_to_90", "d90_to_365", "over_365d"]]
r = table(wt, r, d, ["Issues in window", "Open issues", "% still open", "Median age (days)", "90th percentile age",
                     "Oldest (days)", "Under 30 days", "30 to 90 days", "90 to 365 days", "Over 365 days"],
          {"median_age_days": "#,##0", "p90_age_days": "#,##0", "oldest_days": "#,##0"}, pct=("pct_still_open",))
r = section(wt, r, "Bug-to-feature ratio",
            "Depends on how maintainers label issues. Check the share labelled before comparing.")
d = bfr[["bugs", "features", "other", "bug_to_feature_ratio", "pct_labelled_bug_or_feature"]]
r = table(wt, r, d, ["Bug issues", "Feature issues", "Other issues", "Bug-to-feature ratio", "% labelled bug or feature"],
          {"bug_to_feature_ratio": "0.00"}, pct=("pct_labelled_bug_or_feature",))
r = section(wt, r, "Pull request merge time (days)")
d = prm[["prs", "merged_prs", "pct_merged", "median_days_to_merge", "p90_days_to_merge"]]
r = table(wt, r, d, ["Pull requests", "Merged", "% merged", "Median days to merge", "90th percentile days"],
          {"median_days_to_merge": "#,##0.00", "p90_days_to_merge": "#,##0.0"}, pct=("pct_merged",))
r = section(wt, r, "Pull requests with and without backports",
            "Backport PRs (title contains 'backport') are merged within hours and can make a repository look faster than it is.")
d = backport[["prs", "backport_prs", "pct_backport", "median_days_all", "median_days_excl_backports", "pct_merged_excl_backports"]]
r = table(wt, r, d, ["Pull requests", "Backport PRs", "% backport", "Median days, all PRs",
                     "Median days, no backports", "% merged, no backports"],
          {"median_days_all": "#,##0.00", "median_days_excl_backports": "#,##0.00", "pct_backport": "0.0%",
           "pct_merged_excl_backports": "0.0%"})
r = section(wt, r, "Release cadence (stable releases, 2023-2025)")
d = rel[["stable_releases_in_window", "releases_per_year", "gaps_measured", "median_gap_days"]]
r = table(wt, r, d, ["Stable releases", "Per year", "Gaps measured", "Median days between releases"],
          {"releases_per_year": "#,##0.0", "median_gap_days": "#,##0.0"})
widths(wt, {"A": 16, **{c: 19 for c in "BCDEFGHIJK"}})

# ================================================================ Statistics
wsx = wb.create_sheet("Statistics")
title(wsx, "Are the differences real, and how big?",
      "Tests: Kruskal-Wallis (3 repos), Mann-Whitney U (pairs, Bonferroni x3), chi-square (percentages). Outliers flagged, not removed.")
r = 4
r = section(wsx, r, "All three repositories at once (Kruskal-Wallis)",
            "With thousands of issues almost every p-value is tiny, so judge by the effect size (eta-squared).")
r = plain_table(wsx, r, kw, ["Metric", "n", "H", "p-value", "Effect size (eta-squared)", "Effect"],
                {"eta_squared": "0.000", "H": "#,##0.0", "n": "#,##0"})
r = section(wsx, r, "Two repositories at a time (Mann-Whitney U, corrected p-values)",
            "Cliff's delta runs from -1 to +1. Under 0.147 negligible, 0.147-0.33 small, 0.33-0.474 medium, above large.")
r = plain_table(wsx, r, pw, ["Metric", "Repo A", "Repo B", "Median A", "Median B", "Cliff's delta", "Effect",
                             "Tends to be larger", "p (adjusted)"],
                {"cliffs_delta": "0.000", "median_A": "#,##0.00", "median_B": "#,##0.00"})
r = section(wsx, r, "Percentages (chi-square)",
            "Cramer's V: under 0.1 negligible, 0.1-0.3 small, 0.3-0.5 medium, above large.")
pp = pr_prop.copy()
for c in ("numpy %", "pandas %", "scikit-learn %"):
    pp[c] = pp[c] / 100
r = plain_table(wsx, r, pp, ["Metric", "numpy", "pandas", "scikit-learn", "Chi-square", "p-value", "Cramer's V", "Effect"],
                {"numpy %": "0.0%", "pandas %": "0.0%", "scikit-learn %": "0.0%", "chi2": "#,##0.0", "cramers_v": "0.000"})
r = section(wsx, r, "Percentage gaps between pairs (percentage points)")
r = plain_table(wsx, r, pr_prop_pw, ["Metric", "Repo A", "Repo B", "Difference (pts)", "p (adjusted)"],
                {"difference_pct_points": "0.0"})
if os.path.exists(os.path.join(CLEAN, "stats_pr_no_backport.csv")):
    nb = read("stats_pr_no_backport")
    r = section(wsx, r, "PR merge time without backports (Mann-Whitney U)")
    r = plain_table(wsx, r, nb, ["Repo A", "Repo B", "Cliff's delta", "Effect", "p (adjusted)"], {"cliffs_delta": "0.000"})
widths(wsx, {"A": 38, "B": 14, "C": 16, "D": 14, "E": 18, "F": 14, "G": 14, "H": 18, "I": 14})

# ================================================================ ML
wm = wb.create_sheet("ML")
title(wm, "Predicting slow resolution (not closed within 90 days)",
      "Logistic regression, creation-time features only. Train: created 2023-2024. Test: created 2025. A baseline, not tuned.")
r = 4
r = section(wm, r, "Model comparison (test set)",
            "Model B is the headline. Model C uses issue-type labels, some of which are added after an issue is opened.")
ml2 = ml.copy()
r = plain_table(wm, r, ml2, ["Model", "Features", "ROC AUC", "Accuracy", "Precision (slow)", "Recall (slow)", "F1 (slow)"],
                {c: "0.000" for c in ["roc_auc", "accuracy", "precision_slow", "recall_slow", "f1_slow"]})
wm.cell(row=r - 1, column=1, value="AUC 0.5 is a coin flip. The model is class-balanced, so its accuracy can sit below the 'always predict the common answer' baseline "
        "while still catching more slow issues.").font = f_sub
r += 1
coef["name"] = coef["feature"].str.replace(r"^(cat|num|txt)__", "", regex=True)
r = section(wm, r, "What the model learned: non-text features",
            "Odds ratio above 1 = more likely to be slow. Compare values within the same group. Associations, not causes.")
nt = coef[coef["group"] != "txt"].sort_values("coef", ascending=False)[["name", "odds_ratio"]]
r = plain_table(wm, r, nt, ["Feature", "Odds ratio"], {"odds_ratio": "0.00"})
words = coef[coef["group"] == "txt"]
r = section(wm, r, "Title words that push toward SLOW (top 10)",
            "Single-word effects are overstated (TF-IDF weights). The theme, feature wording vs bug wording, is the finding.")
r = plain_table(wm, r, words.sort_values("coef", ascending=False).head(10)[["name", "odds_ratio"]], ["Word", "Odds ratio"], {"odds_ratio": "0.00"})
r = section(wm, r, "Title words that push toward FAST (top 10)")
r = plain_table(wm, r, words.sort_values("coef").head(10)[["name", "odds_ratio"]], ["Word", "Odds ratio"], {"odds_ratio": "0.00"})
widths(wm, {"A": 36, "B": 38, "C": 12, "D": 12, "E": 16, "F": 14, "G": 12})

# ================================================================ Notes
wn = wb.create_sheet("Notes")
title(wn, "Method, definitions and limitations")
lines = [
    ("PURPOSE", None),
    ("", "Compare the engineering backlog health of numpy, pandas and scikit-learn using public GitHub data, and find what predicts slow issue resolution."),
    ("DATA", None),
    ("", f"GitHub REST API, public repositories, extracted {extraction}. Issues and pull requests created 2023-01-01 to 2025-12-31. "
         "Bot-authored items are excluded. Open and closed counts change daily."),
    ("", "Open issues created before 2023 are not in the dataset, so backlog numbers are smaller than the totals shown on GitHub."),
    ("KPI DEFINITIONS", None),
    ("", "First response: first comment on an issue by a human who is not the issue author. An issue closed without any comment counts as 'no response'."),
    ("", "Time to close: closed date minus created date, in days. The median counts closed issues only; the 90-day rate counts all issues."),
    ("", "Backlog age: for open issues, extraction date minus created date, in days."),
    ("", "Bug-to-feature ratio: bug-labelled issues divided by feature-labelled issues, using a per-repository label mapping. If both labels are present the issue counts as a bug."),
    ("", "PR merge time: merged date minus created date, in days. Backport PRs (title contains 'backport') are also shown separately."),
    ("", "Release cadence: median days between stable (non-pre-release) releases published 2023-2025."),
    ("STATISTICS", None),
    ("", "Medians are reported because the data is heavily right-skewed. Outliers are flagged (1.5 x IQR on a log scale) and kept; rank-based tests are not distorted by them."),
    ("", "Kruskal-Wallis for three repositories, Mann-Whitney U for pairs with Bonferroni correction, chi-square for percentages. Effect sizes are shown next to p-values."),
    ("ML", None),
    ("", "Target: issue not closed within 90 days. Features known at creation only. Train on 2023-2024, test on 2025. Logistic regression, default settings, a shuffled-label check found no leakage."),
    ("LIMITATIONS", None),
    ("", "The comparison between repositories is observational. Differences cannot be attributed to causes such as team size, process or user base."),
    ("", "Issues from one repository are not independent of each other (same maintainers, shared busy periods)."),
    ("", "Label-based measures (bug-to-feature ratio, issue type) reflect how each project labels issues."),
    ("", "'Slow' in the ML task mixes issues closed late with issues never closed."),
    ("INDEPENDENCE", None),
    ("", "This is an independent analysis of public data. I have not worked with these teams."),
]
r = 3
for head, text in lines:
    if text is None:
        r += 1
        wn.cell(row=r, column=1, value=head).font = f_sect
    else:
        c = wn.cell(row=r, column=1, value=text)
        c.font, c.alignment = f_norm, Alignment(wrap_text=True, vertical="top")
        wn.row_dimensions[r].height = 15 * (1 + len(text) // 125)
    r += 1
widths(wn, {"A": 130})

from openpyxl.worksheet.properties import PageSetupProperties
for sheet in wb.worksheets:                      # print-friendly: landscape, one page wide
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)

os.makedirs(os.path.dirname(OUT), exist_ok=True)
wb.save(OUT)
print("Saved:", OUT)
