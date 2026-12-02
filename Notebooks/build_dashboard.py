# Project 4: interactive dashboard (one HTML file you open in your browser)
import os, sqlite3, html
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from plotly.offline import get_plotlyjs

BASE = r"C:\Product Health and Backlog Analytics from the GitHub API"
CLEAN = os.path.join(BASE, "data_clean")
DOCS = os.path.join(BASE, "Documents")
DB_PATH = os.path.join(BASE, "database", "github_health.db")
OUT = os.path.join(BASE, "Dashboard", "product_health_dashboard.html")

SHORT = {"pandas-dev/pandas": "pandas", "numpy/numpy": "numpy", "scikit-learn/scikit-learn": "scikit-learn"}
REPOS = ["numpy", "pandas", "scikit-learn"]
COLORS = {"numpy": "#2E75B6", "pandas": "#ED7D31", "scikit-learn": "#70AD47"}
CFG = {"responsive": True, "displaylogo": False}


def read(name):
    return pd.read_csv(os.path.join(CLEAN, name + ".csv"))


def by_repo(df):
    d = df.copy()
    d["repo"] = d["repo"].map(SHORT)
    return d.set_index("repo").loc[REPOS]


# ------------------------------------------------------------------ load data
sc = by_repo(read("kpi_09_scorecard"))
fun = by_repo(read("kpi_01_funnel"))
clo = by_repo(read("kpi_08_closure_reasons"))
bkl = by_repo(read("kpi_04_backlog_age"))
ml = read("ml_model_comparison")
coef = read("ml_coefficients")

con = sqlite3.connect(DB_PATH)
iss = pd.read_sql("SELECT repo, issue_type, author_association, created_at, state, days_to_close, "
                  "first_response_hours FROM issues WHERE is_bot_author = 0", con)
prs = pd.read_sql("SELECT repo, title, merged, days_to_merge FROM pull_requests WHERE is_bot_author = 0", con)
rel = pd.read_sql("SELECT repo, tag_name, published_at, prerelease FROM releases", con)
con.close()

iss["repo"] = iss["repo"].map(SHORT)
iss["created_at"] = pd.to_datetime(iss["created_at"])
iss["closed_90d"] = (iss["days_to_close"] <= 90).astype(int)
iss["still_open"] = (iss["state"] == "open").astype(int)
iss["month"] = iss["created_at"].dt.to_period("M").dt.start_time
iss["quarter"] = iss["created_at"].dt.to_period("Q").dt.start_time
iss["who"] = np.where(iss["author_association"].isin(["OWNER", "MEMBER", "COLLABORATOR"]),
                      "Opened by a maintainer", "Opened by an outside contributor")

prs["repo"] = prs["repo"].map(SHORT)
prs_nb = prs[~prs["title"].str.contains("backport", case=False, na=False)].copy()
pr_median_nb = prs_nb[prs_nb["merged"] == 1].groupby("repo")["days_to_merge"].median().loc[REPOS]

rel["repo"] = rel["repo"].map(SHORT)
rel["published_at"] = pd.to_datetime(rel["published_at"])
rel = rel[rel["prerelease"] == 0].sort_values(["repo", "published_at"])
rel_win = rel[(rel["published_at"] >= "2023-01-01") & (rel["published_at"] < "2026-01-01")]

extraction = "unknown"
try:
    with open(os.path.join(DOCS, "extraction_log.txt"), encoding="utf-8") as f:
        extraction = f.readline().split(":", 1)[1].strip()
except Exception:
    pass


# ------------------------------------------------------------------ figure helpers
def style(fig, height=470, title=None, has_menu=False):
    top = 120 if has_menu else (70 if title else 30)
    fig.update_layout(template="plotly_white", font=dict(family="Arial, sans-serif", size=13),
                      height=height + (50 if has_menu else 0), margin=dict(l=70, r=30, t=top, b=70),
                      legend=dict(orientation="h", y=-0.18, x=0),
                      title=dict(text=title, x=0.01, y=0.97, yanchor="top", font=dict(size=16)) if title else None)
    return fig


def menu(buttons, y=1.12):
    return dict(type="dropdown", direction="down", x=0.0, xanchor="left", y=y, yanchor="top",
                buttons=buttons, bgcolor="#ffffff", bordercolor="#bbbbbb")


def div(fig):
    return fig.to_html(full_html=False, include_plotlyjs=False, config=CFG)


def mask(n_total, per_group, group):
    return [(k // per_group) == group for k in range(n_total)]


# ------------------------------------------------------------------ 1. funnel
def fig_funnel():
    stages = ["Opened", "Got a first human response", "Closed"]
    fig = go.Figure()
    for r in REPOS:
        c = [fun.loc[r, "opened"], fun.loc[r, "got_first_response"], fun.loc[r, "closed"]]
        fig.add_trace(go.Bar(x=stages, y=c, name=r, marker_color=COLORS[r], texttemplate="%{y:,}",
                             hovertemplate="%{x}<br>%{y:,} issues<extra>" + r + "</extra>"))
    for r in REPOS:
        c = np.array([fun.loc[r, "opened"], fun.loc[r, "got_first_response"], fun.loc[r, "closed"]], dtype=float)
        fig.add_trace(go.Bar(x=stages, y=c / c[0] * 100, name=r, marker_color=COLORS[r], visible=False,
                             showlegend=False, texttemplate="%{y:.1f}%",
                             hovertemplate="%{x}<br>%{y:.1f}% of opened issues<extra>" + r + "</extra>"))
    fig.update_layout(barmode="group", updatemenus=[menu([
        dict(label="Number of issues", method="update",
             args=[{"visible": [True] * 3 + [False] * 3}, {"yaxis.title.text": "Issues", "yaxis.range": None}]),
        dict(label="% of opened issues", method="update",
             args=[{"visible": [False] * 3 + [True] * 3}, {"yaxis.title.text": "% of opened issues", "yaxis.range": [0, 105]}]),
    ])], yaxis_title="Issues")
    return style(fig, 480, "Issue funnel: opened, first response, closed", True)


def fig_closure():
    fig = go.Figure()
    parts = [("Completed", "completed", "#4C78A8"), ("Closed as not planned", "not_planned", "#E45756"),
             ("Other or unknown", "other_or_unknown", "#B8B8B8")]
    for lab, col, colr in parts:
        vals = (clo[col] / clo["closed"] * 100).values
        fig.add_trace(go.Bar(y=REPOS, x=vals, orientation="h", name=lab, marker_color=colr,
                             texttemplate="%{x:.1f}%", hovertemplate="%{y}: %{x:.1f}% of closed issues<extra>" + lab + "</extra>"))
    fig.update_layout(barmode="stack", xaxis=dict(title="% of closed issues", range=[0, 100]))
    return style(fig, 330, "How closed issues were closed")


# ------------------------------------------------------------------ 2. speed
def fig_box():
    data = [
        ("First response (hours)", "Hours", {r: iss.loc[(iss.repo == r) & iss.first_response_hours.notna(), "first_response_hours"].clip(lower=0.01) for r in REPOS}),
        ("Time to close (days, closed issues)", "Days", {r: iss.loc[(iss.repo == r) & iss.days_to_close.notna(), "days_to_close"].clip(lower=0.01) for r in REPOS}),
        ("PR merge time (days, merged PRs, no backports)", "Days", {r: prs_nb.loc[(prs_nb.repo == r) & (prs_nb.merged == 1), "days_to_merge"].clip(lower=0.01) for r in REPOS}),
    ]
    fig = go.Figure()
    for i, (_, _, d) in enumerate(data):
        for r in REPOS:
            fig.add_trace(go.Box(y=d[r], name=r, marker_color=COLORS[r], boxpoints=False, visible=(i == 0),
                                 showlegend=False, line=dict(width=1.5)))
    buttons = [dict(label=name, method="update",
                    args=[{"visible": mask(9, 3, i)}, {"yaxis.title.text": unit}]) for i, (name, unit, _) in enumerate(data)]
    fig.update_layout(updatemenus=[menu(buttons)], yaxis=dict(type="log", title="Hours"))
    return style(fig, 480, "How long things take (log scale; box = middle 50%, line = median)", True)


def fig_cdf():
    grid = np.logspace(-2, 3.1, 170)
    specs = [
        ("Issues closed within X days", "Days since opened", iss, "days_to_close", [7, 30, 90]),
        ("Issues answered within X hours", "Hours since opened", iss, "first_response_hours", [24, 48, 168]),
        ("PRs merged within X days (no backports)", "Days since opened", prs_nb, "days_to_merge", [1, 7, 30]),
    ]
    fig = go.Figure()
    for i, (_, _, df, col, refs) in enumerate(specs):
        for r in REPOS:
            sub = df[df.repo == r]
            v = np.sort(sub[col].dropna().values)
            y = np.searchsorted(v, grid, side="right") / len(sub) * 100
            fig.add_trace(go.Scatter(x=grid, y=y, mode="lines", name=r, line=dict(color=COLORS[r], width=3),
                                     visible=(i == 0), showlegend=True,
                                     hovertemplate="%{y:.1f}% of ALL items within %{x:,.1f}<extra>" + r + "</extra>"))
        for ref in refs:
            fig.add_trace(go.Scatter(x=[ref, ref], y=[0, 100], mode="lines", line=dict(color="#999999", dash="dot", width=1),
                                     hoverinfo="skip", showlegend=False, visible=(i == 0)))
    buttons = []
    for i, (name, xt, _, _, _) in enumerate(specs):
        vis = [(k // 6) == i for k in range(18)]
        buttons.append(dict(label=name, method="update", args=[{"visible": vis}, {"xaxis.title.text": xt, "yaxis.title.text": "% of ALL items"}]))
    fig.update_layout(updatemenus=[menu(buttons)], xaxis=dict(type="log", title="Days since opened"),
                      yaxis=dict(title="% of ALL items", range=[0, 100]), hovermode="x unified")
    return style(fig, 480, "Share resolved over time (counts every item, including ones never resolved)", True)


# ------------------------------------------------------------------ 3. backlog
def fig_buckets():
    fig = go.Figure()
    parts = [("Under 30 days", "under_30d", "#FDD9B5"), ("30 to 90 days", "d30_to_90", "#FDAE6B"),
             ("90 to 365 days", "d90_to_365", "#E6550D"), ("Over 365 days", "over_365d", "#843C0C")]
    for lab, col, colr in parts:
        fig.add_trace(go.Bar(x=REPOS, y=bkl[col].values, name=lab, marker_color=colr, texttemplate="%{y:,}",
                             hovertemplate="%{x}: %{y:,} open issues<extra>" + lab + "</extra>"))
    fig.update_layout(barmode="stack", yaxis_title="Open issues")
    return style(fig, 450, "Open backlog by age (issues created 2023-2025)")


def fig_cohort():
    g = iss.groupby(["repo", "quarter"])["still_open"].mean().mul(100).reset_index()
    fig = go.Figure()
    for r in REPOS:
        s = g[g.repo == r]
        fig.add_trace(go.Scatter(x=s["quarter"], y=s["still_open"], mode="lines+markers", name=r,
                                 line=dict(color=COLORS[r], width=3),
                                 hovertemplate="Created in quarter starting %{x|%b %Y}<br>%{y:.1f}% still open<extra>" + r + "</extra>"))
    fig.update_layout(yaxis=dict(title="% still open", rangemode="tozero"), xaxis_title="Quarter the issue was opened")
    return style(fig, 450, "Which cohorts are still open? (share of each quarter's issues)")


# ------------------------------------------------------------------ 4. trends
def fig_trends():
    mon = iss.groupby(["repo", "month"]).size().rename("n").reset_index()
    q90 = iss.groupby(["repo", "quarter"])["closed_90d"].mean().mul(100).rename("v").reset_index()
    qfr = iss[iss.first_response_hours.notna()].groupby(["repo", "quarter"])["first_response_hours"].median().rename("v").reset_index()
    qopen = iss.groupby(["repo", "quarter"])["still_open"].mean().mul(100).rename("v").reset_index()
    sets = [("Issues opened per month", mon, "month", "n", "Issues", "%{y:,} issues opened"),
            ("% closed within 90 days (by quarter opened)", q90, "quarter", "v", "% closed within 90 days", "%{y:.1f}%"),
            ("Median first response, hours (by quarter opened)", qfr, "quarter", "v", "Hours", "%{y:.1f} hours"),
            ("% still open (by quarter opened)", qopen, "quarter", "v", "% still open", "%{y:.1f}%")]
    fig = go.Figure()
    for i, (_, df, xcol, ycol, _, hov) in enumerate(sets):
        for r in REPOS:
            s = df[df.repo == r]
            fig.add_trace(go.Scatter(x=s[xcol], y=s[ycol], mode="lines+markers", name=r, visible=(i == 0),
                                     showlegend=True, line=dict(color=COLORS[r], width=2.5), marker=dict(size=5),
                                     hovertemplate="%{x|%b %Y}: " + hov + "<extra>" + r + "</extra>"))
    buttons = [dict(label=name, method="update", args=[{"visible": mask(12, 3, i)}, {"yaxis.title.text": yt}])
               for i, (name, _, _, _, yt, _) in enumerate(sets)]
    fig.update_layout(updatemenus=[menu(buttons)], yaxis=dict(title="Issues", rangemode="tozero"), hovermode="x unified")
    return style(fig, 470, "Trends over time", True)


# ------------------------------------------------------------------ 5. releases
def fig_releases():
    fig = make_subplots(rows=2, cols=1, row_heights=[0.45, 0.55], vertical_spacing=0.18,
                        subplot_titles=("Each stable release (marker = one release)", "Stable releases per year"))
    for r in REPOS:
        s = rel_win[rel_win.repo == r]
        fig.add_trace(go.Scatter(x=s["published_at"], y=[r] * len(s), mode="markers", name=r,
                                 marker=dict(color=COLORS[r], size=11, symbol="diamond"), text=s["tag_name"],
                                 hovertemplate="%{text}<br>%{x|%d %b %Y}<extra>" + r + "</extra>"), row=1, col=1)
    yr = rel_win.assign(year=rel_win["published_at"].dt.year.astype(str)).groupby(["repo", "year"]).size().rename("n").reset_index()
    for r in REPOS:
        s = yr[yr.repo == r]
        fig.add_trace(go.Bar(x=s["year"], y=s["n"], name=r, marker_color=COLORS[r], showlegend=False,
                             texttemplate="%{y}", hovertemplate="%{x}: %{y} stable releases<extra>" + r + "</extra>"), row=2, col=1)
    fig.update_yaxes(categoryorder="array", categoryarray=REPOS[::-1], row=1, col=1)
    fig.update_yaxes(title_text="Releases", row=2, col=1)
    fig.update_layout(barmode="group")
    return style(fig, 640)


# ------------------------------------------------------------------ 6. predictors
def fig_groups():
    fig = make_subplots(rows=1, cols=2, shared_yaxes=True, horizontal_spacing=0.06,
                        subplot_titles=("By issue type", "By who opened the issue"))
    t = iss.groupby(["repo", "issue_type"])["closed_90d"].mean().mul(100).reset_index()
    w = iss.groupby(["repo", "who"])["closed_90d"].mean().mul(100).reset_index()
    for r in REPOS:
        s = t[t.repo == r].set_index("issue_type").reindex(["Bug", "Feature", "Other"])
        fig.add_trace(go.Bar(x=s.index, y=s["closed_90d"], name=r, marker_color=COLORS[r], texttemplate="%{y:.0f}%",
                             hovertemplate="%{x}: %{y:.1f}% closed within 90 days<extra>" + r + "</extra>"), row=1, col=1)
        s = w[w.repo == r].set_index("who").reindex(["Opened by a maintainer", "Opened by an outside contributor"])
        fig.add_trace(go.Bar(x=s.index, y=s["closed_90d"], name=r, marker_color=COLORS[r], showlegend=False,
                             texttemplate="%{y:.0f}%", hovertemplate="%{x}: %{y:.1f}% closed within 90 days<extra>" + r + "</extra>"), row=1, col=2)
    fig.update_yaxes(title_text="% closed within 90 days", range=[0, 100], row=1, col=1)
    fig.update_layout(barmode="group")
    return style(fig, 460, "What goes with faster closure? (associations, not causes)")


def odds_bar(names, odds, color):
    """Bars that start at 1 (no effect): to the right = more likely slow, to the left = more likely fast."""
    odds = np.asarray(odds, dtype=float)
    return go.Bar(y=list(names), x=odds - 1, base=1, orientation="h", marker_color=color,
                  customdata=odds, text=[f"{v:.2f}" for v in odds], textposition="outside", cliponaxis=False,
                  hovertemplate="%{y}: odds ratio %{customdata:.2f}<extra></extra>")


def fig_odds():
    nt = coef[coef["group"] != "txt"].copy()
    nt["name"] = nt["feature"].str.replace(r"^(cat|num)__", "", regex=True)
    nt = nt.sort_values("odds_ratio")
    cols = ["#C0392B" if v > 1 else "#2E86C1" for v in nt["odds_ratio"]]
    fig = go.Figure(odds_bar(nt["name"], nt["odds_ratio"], cols))
    fig.add_vline(x=1, line_dash="dot", line_color="#666666")
    lo, hi = float(nt["odds_ratio"].min()), float(nt["odds_ratio"].max())
    fig.update_layout(xaxis=dict(type="log", range=[np.log10(min(lo, 1) * 0.8), np.log10(max(hi, 1) * 1.4)],
                                 title="Odds ratio of NOT closing within 90 days (1 = no effect; right/red = slower, left/blue = faster)"))
    return style(fig, max(380, 26 * len(nt) + 140), "Model B: creation-time features")


def fig_words():
    w = coef[coef["group"] == "txt"].copy()
    w["name"] = w["feature"].str.replace(r"^txt__", "", regex=True)
    slow = w.sort_values("odds_ratio", ascending=False).head(10).iloc[::-1]
    fast = w.sort_values("odds_ratio").head(10).iloc[::-1]
    fig = make_subplots(rows=1, cols=2, horizontal_spacing=0.2,
                        subplot_titles=("Title words that go with SLOW closure", "Title words that go with FAST closure"))
    fig.add_trace(odds_bar(slow["name"], slow["odds_ratio"], "#C0392B"), row=1, col=1)
    fig.add_trace(odds_bar(fast["name"], fast["odds_ratio"], "#2E86C1"), row=1, col=2)
    fig.update_xaxes(type="log", range=[0, np.log10(max(float(slow["odds_ratio"].max()), 2) * 1.5)], title_text="Odds ratio", row=1, col=1)
    fig.update_xaxes(type="log", range=[np.log10(max(float(fast["odds_ratio"].min()), 0.01) * 0.7), 0], title_text="Odds ratio", row=1, col=2)
    fig.add_vline(x=1, line_dash="dot", line_color="#666666", row=1, col=1)
    fig.add_vline(x=1, line_dash="dot", line_color="#666666", row=1, col=2)
    fig.update_layout(showlegend=False)
    return style(fig, 450)


def fig_auc():
    m = ml.copy()
    m["label"] = m["model"].map({"Baseline": "Coin flip", "A": "A: basics", "B": "B: + title words", "C": "C: + issue-type label"})
    colors = ["#B8B8B8", "#9DB9D8", "#2E75B6", "#9DB9D8"]
    fig = go.Figure(go.Bar(x=m["label"], y=m["roc_auc"], marker_color=colors, texttemplate="%{y:.3f}",
                           hovertemplate="%{x}: AUC %{y:.3f}<extra></extra>"))
    fig.update_layout(yaxis=dict(title="ROC AUC (0.5 = coin flip)", range=[0.4, 0.75]))
    return style(fig, 380, "How well can slow closure be predicted? (test set: issues from 2025)")


# ------------------------------------------------------------------ overview (HTML)
def fmt_card(repo):
    s = sc.loc[repo]
    rows = [("Issues in window", f"{int(s['issues']):,}"),
            ("Median first response", f"{s['median_first_response_hours']:.1f} hours"),
            ("Closed within 90 days", f"{s['pct_closed_90d']:.1f}%"),
            ("Median age of open issues", f"{s['median_backlog_age_days']:,.0f} days"),
            ("Median PR merge (no backports)", f"{pr_median_nb[repo]:.2f} days"),
            ("Stable releases per year", f"{s['releases_per_year']:.1f}")]
    body = "".join(f"<div class='row'><span>{a}</span><b>{b}</b></div>" for a, b in rows)
    return f"<div class='card' style='border-top:6px solid {COLORS[repo]}'><h3>{repo}</h3>{body}</div>"


def score_table():
    spec = [
        ("Issues with a first human response (%)", sc["pct_responded"], "{:.1f}%", "high"),
        ("Median first response (hours)", sc["median_first_response_hours"], "{:.1f}", "low"),
        ("Median time to close (days, closed only)", sc["median_days_to_close"], "{:.1f}", "low"),
        ("Issues closed within 90 days (%)", sc["pct_closed_90d"], "{:.1f}%", "high"),
        ("Issues still open (%)", 100 - sc["pct_closed"], "{:.1f}%", "low"),
        ("Median age of open issues (days)", sc["median_backlog_age_days"], "{:,.0f}", "low"),
        ("Bug-to-feature ratio", sc["bug_to_feature"], "{:.2f}", None),
        ("Median PR merge time, no backports (days)", pr_median_nb, "{:.2f}", "low"),
        ("Stable releases per year", sc["releases_per_year"], "{:.1f}", None),
    ]
    head = "<tr><th>KPI</th>" + "".join(f"<th>{r}</th>" for r in REPOS) + "</tr>"
    out = [head]
    for lab, vals, f, d in spec:
        vals = vals.loc[REPOS]
        best = vals.idxmin() if d == "low" else vals.idxmax() if d == "high" else None
        tds = "".join(f"<td class='{'best' if r == best else ''}'>{f.format(vals[r])}</td>" for r in REPOS)
        out.append(f"<tr><td>{lab}</td>{tds}</tr>")
    return "<table class='kpi'>" + "".join(out) + "</table>"


overview = f"""
<div class='cards'>{''.join(fmt_card(r) for r in REPOS)}</div>
<h2>Scorecard</h2>
<p class='note'>Green marks the best value on that single KPI. It is not an overall ranking: no repository wins every row.</p>
{score_table()}
<h2>How to read this dashboard</h2>
<ul>
<li>The cards and the table show the same numbers as the Excel summary.</li>
<li>Use the tabs above. On most charts, <b>click a repository in the legend</b> to hide it, <b>double-click</b> to show only that one, and use the <b>drop-down</b> at the top-left of a chart to switch measure.</li>
<li>Medians are used throughout, because a few very slow items would distort averages.</li>
<li>'Median time to close' only counts closed issues. The <b>Speed</b> tab's cumulative chart counts every issue, so it is the fairer comparison.</li>
</ul>
"""

method = """
<h2>Method and definitions</h2>
<ul>
<li><b>Data:</b> GitHub REST API, public repositories numpy/numpy, pandas-dev/pandas and scikit-learn/scikit-learn. Issues and pull requests created 2023-01-01 to 2025-12-31. Bot-authored items are excluded.</li>
<li><b>First response:</b> first comment on an issue by a human who is not the author. An issue closed without a comment counts as 'no response'.</li>
<li><b>Time to close:</b> closed date minus created date. <b>Backlog age:</b> extraction date minus created date, for open issues. Open issues created before 2023 are not in the data.</li>
<li><b>Bug-to-feature ratio:</b> uses a per-repository label mapping, so it reflects how each project labels issues.</li>
<li><b>PR merge time:</b> backport pull requests (title contains 'backport') are removed, because they merge within hours and make one repository look faster.</li>
<li><b>Release cadence:</b> stable (non-pre-release) versions only.</li>
<li><b>Statistics:</b> medians, Kruskal-Wallis and Mann-Whitney tests with Bonferroni correction, chi-square for percentages, effect sizes reported. Most differences between repositories are small. See the Excel file for the tests.</li>
<li><b>Prediction:</b> logistic regression on information known when an issue is opened. Trained on 2023-2024, tested on 2025. A baseline, not tuned.</li>
</ul>
<h2>Limitations</h2>
<ul>
<li>The comparison between repositories is <b>observational</b>. Differences cannot be attributed to causes such as team size, process or user base.</li>
<li>Issues from one repository are not independent of each other.</li>
<li>Label-based measures reflect each project's labelling habits.</li>
<li>'Slow' in the prediction task mixes issues closed late with issues never closed.</li>
<li>This is an independent analysis of public data. It is not affiliated with these projects.</li>
</ul>
"""

# ------------------------------------------------------------------ assemble the page
tabs = [
    ("overview", "Overview", overview),
    ("funnel", "Issue funnel", "<p class='note'>Stages are not a strict sequence: an issue can be closed without any human comment.</p>"
                                + div(fig_funnel()) + div(fig_closure())),
    ("speed", "Speed", "<p class='note'>Top: the spread of times (log scale). Bottom: the share of ALL items resolved within a given time. "
                       "Items that never get resolved stay below 100%, so this view cannot flatter a repository with a stale backlog.</p>"
                       + div(fig_box()) + div(fig_cdf())),
    ("backlog", "Backlog", "<p class='note'>Only issues created 2023-2025 are included, so older open issues are not counted.</p>"
                           + div(fig_buckets()) + div(fig_cohort())),
    ("trends", "Trends", div(fig_trends())),
    ("releases", "Releases", "<p class='note'>Stable releases published 2023-2025 (pre-releases excluded).</p>" + div(fig_releases())),
    ("predict", "What predicts slow closure", "<p class='note'>These are associations, not causes. 'Slow' = not closed within 90 days (including still open). "
                                              "The model uses only information known when the issue is opened.</p>"
                                              + div(fig_groups()) + div(fig_auc()) + div(fig_odds()) + div(fig_words())
                                              + "<p class='note'>Odds ratio above 1 means more likely to be slow. Single-word effects are overstated; the theme (feature wording vs bug wording) is the finding.</p>"),
    ("method", "Method and limits", method),
]
nav = "".join(f"<button class='tabbtn{' active' if i == 0 else ''}' onclick=\"showTab('{tid}', this)\">{html.escape(name)}</button>"
              for i, (tid, name, _) in enumerate(tabs))
panels = "".join(f"<section class='tab' id='{tid}' style='display:{'block' if i == 0 else 'none'}'>{body}</section>"
                 for i, (tid, _, body) in enumerate(tabs))

page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Product Health Review: numpy, pandas, scikit-learn</title>
<script>{get_plotlyjs()}</script>
<style>
body {{ font-family: Arial, sans-serif; margin: 0; background: #f6f7f9; color: #222; }}
header {{ background: #1F3864; color: #fff; padding: 18px 28px; }}
header h1 {{ margin: 0; font-size: 22px; }}
header p {{ margin: 6px 0 0; font-size: 13px; opacity: .9; }}
nav {{ background: #fff; border-bottom: 1px solid #ddd; padding: 0 20px; position: sticky; top: 0; z-index: 5; overflow-x: auto; white-space: nowrap; }}
.tabbtn {{ border: none; background: none; padding: 14px 16px; font-size: 14px; cursor: pointer; color: #444; border-bottom: 3px solid transparent; }}
.tabbtn.active {{ color: #1F3864; border-bottom-color: #1F3864; font-weight: bold; }}
main {{ max-width: 1150px; margin: 0 auto; padding: 18px 20px 40px; }}
.tab {{ background: #fff; border-radius: 8px; padding: 18px 22px; box-shadow: 0 1px 3px rgba(0,0,0,.08); }}
.note {{ color: #555; font-size: 13px; margin: 4px 0 12px; }}
.cards {{ display: flex; gap: 16px; flex-wrap: wrap; }}
.card {{ flex: 1 1 300px; background: #fafafa; border: 1px solid #e3e3e3; border-radius: 8px; padding: 6px 16px 14px; }}
.card h3 {{ margin: 12px 0 8px; font-size: 18px; }}
.row {{ display: flex; justify-content: space-between; padding: 6px 0; border-bottom: 1px solid #eee; font-size: 14px; }}
table.kpi {{ border-collapse: collapse; width: 100%; font-size: 14px; }}
table.kpi th {{ background: #1F3864; color: #fff; padding: 8px 10px; text-align: left; }}
table.kpi td {{ padding: 8px 10px; border-bottom: 1px solid #e5e5e5; }}
table.kpi td.best {{ background: #C6EFCE; font-weight: bold; }}
h2 {{ color: #1F3864; font-size: 17px; margin-top: 26px; }}
footer {{ text-align: center; font-size: 12px; color: #666; padding: 10px; }}
</style></head><body>
<header><h1>Product Health Review: numpy vs pandas vs scikit-learn</h1>
<p>Open-source engineering backlog health from the GitHub API. Issues and pull requests created 2023-01-01 to 2025-12-31. Data extracted {html.escape(extraction)}.
Observational comparison, not causal. Independent analysis of public data.</p></header>
<nav>{nav}</nav>
<main>{panels}</main>
<footer>Built with Python, SQLite and Plotly. Medians, not averages. Differences between repositories are observational.</footer>
<script>
function showTab(id, btn) {{
  document.querySelectorAll('.tab').forEach(function(e) {{ e.style.display = 'none'; }});
  document.getElementById(id).style.display = 'block';
  document.querySelectorAll('.tabbtn').forEach(function(b) {{ b.classList.remove('active'); }});
  btn.classList.add('active');
  setTimeout(function() {{
    document.querySelectorAll('#' + id + ' .plotly-graph-div').forEach(function(d) {{ Plotly.Plots.resize(d); }});
  }}, 60);
}}
</script></body></html>"""

os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w", encoding="utf-8") as f:
    f.write(page)
print("Saved:", OUT, "| size MB:", round(os.path.getsize(OUT) / 1e6, 1))
