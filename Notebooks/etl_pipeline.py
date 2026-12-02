# Project 4 ETL: raw JSON -> clean -> validate -> SQLite
import os, json, sqlite3, time
import pandas as pd

BASE = r"C:\Product Health and Backlog Analytics from the GitHub API"
RAW = os.path.join(BASE, "data_raw")
CLEAN = os.path.join(BASE, "data_clean")
DOCS = os.path.join(BASE, "Documents")
DB_PATH = os.path.join(BASE, "database", "github_health.db")

REPOS = ["pandas-dev/pandas", "numpy/numpy", "scikit-learn/scikit-learn"]
START = pd.Timestamp("2023-01-01 00:00:00", tz="UTC")
END = pd.Timestamp("2025-12-31 23:59:59", tz="UTC")


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def get_snapshot():
    """Extraction date, read from extraction_log.txt (first line)."""
    try:
        with open(os.path.join(DOCS, "extraction_log.txt"), encoding="utf-8") as f:
            first = f.readline()
        return pd.Timestamp(first.split(":", 1)[1].strip()).tz_localize("Asia/Kolkata").tz_convert("UTC")
    except Exception:
        return pd.Timestamp.now(tz="UTC")


SNAPSHOT = get_snapshot()

mapping_path = os.path.join(DOCS, "label_mapping.json")
if not os.path.exists(mapping_path):
    raise FileNotFoundError("label_mapping.json is missing. Do Step 2.3 first.")
with open(mapping_path, encoding="utf-8") as f:
    MAPPING = {r: {"bug": {x.lower() for x in v["bug"]},
                   "feature": {x.lower() for x in v["feature"]}}
               for r, v in json.load(f).items()}


def issue_type(repo, labels):
    low = {l.lower() for l in labels}
    if low & MAPPING[repo]["bug"]:
        return "Bug"
    if low & MAPPING[repo]["feature"]:
        return "Feature"
    return "Other"


def bot_flag(df):
    return (df["author_type"] == "Bot") | df["author"].fillna("").str.endswith("[bot]")


log = []


def check(name, df, mask, action):
    """Count problem rows per repo and record them in the validation log."""
    for repo in REPOS:
        n = int((mask & (df["repo"] == repo)).sum())
        log.append({"check": name, "repo": repo, "rows_affected": n, "action": action})


# ---------- EXTRACT: read the raw files ----------
all_items, all_comments, all_releases = [], [], []
for repo in REPOS:
    b = repo.replace("/", "__")
    for kind, bucket in (("items", all_items), ("comments", all_comments), ("releases", all_releases)):
        d = pd.DataFrame(load_json(os.path.join(RAW, f"{b}_{kind}.json")))
        d["repo"] = repo
        bucket.append(d)
items = pd.concat(all_items, ignore_index=True)
comments = pd.concat(all_comments, ignore_index=True)
releases = pd.concat(all_releases, ignore_index=True)

# ---------- TRANSFORM: issues and pull requests ----------
for c in ["created_at", "closed_at", "updated_at", "merged_at"]:
    items[c] = pd.to_datetime(items[c], utc=True)
items["title"] = items["title"].fillna("").str.strip()
items = items.rename(columns={"comments": "comment_count"})

dup = items.duplicated(["repo", "number"])
check("duplicate issue/PR number", items, dup, "dropped")
items = items[~dup].reset_index(drop=True)

outside = ~items["created_at"].between(START, END)
check("created outside window", items, outside, "dropped")
items = items[~outside].reset_index(drop=True)

issues = items[~items["is_pr"]].copy().reset_index(drop=True)
prs = items[items["is_pr"]].copy().reset_index(drop=True)

# ---- issues ----
issues["labels_text"] = issues["labels"].apply(lambda l: "|".join(l))
issues["issue_type"] = [issue_type(r, l) for r, l in zip(issues["repo"], issues["labels"])]
issues["is_bot_author"] = bot_flag(issues).astype(int)
issues["is_closed"] = (issues["state"] == "closed").astype(int)

check("closed but closed_at missing", issues,
      (issues["state"] == "closed") & issues["closed_at"].isna(), "kept, excluded from time to close")
bad = issues["closed_at"] < issues["created_at"]
check("closed_at earlier than created_at", issues, bad, "closed_at set to missing")
issues.loc[bad, "closed_at"] = pd.NaT
reopened = (issues["state"] == "open") & issues["closed_at"].notna()
check("open issue that has closed_at", issues, reopened, "closed_at set to missing")
issues.loc[reopened, "closed_at"] = pd.NaT
check("empty title", issues, issues["title"] == "", "kept")

issues["days_to_close"] = (issues["closed_at"] - issues["created_at"]).dt.total_seconds() / 86400
issues["followup_days"] = (SNAPSHOT - issues["created_at"]).dt.total_seconds() / 86400
issues["backlog_age_days"] = issues["followup_days"].where(issues["state"] == "open")

# ---- comments and first response ----
comments["created_at"] = pd.to_datetime(comments["created_at"], utc=True)
dup = comments.duplicated("id")
check("duplicate comment id", comments, dup, "dropped")
comments = comments[~dup].reset_index(drop=True)
comments["is_bot"] = bot_flag(comments).astype(int)

keys = set(zip(issues["repo"], issues["number"]))
on_issue = pd.Series([(r, n) in keys for r, n in zip(comments["repo"], comments["issue_number"])],
                     index=comments.index)
comments = comments[on_issue].reset_index(drop=True)  # comments on pull requests are not needed

cand = comments.merge(
    issues[["repo", "number", "author", "created_at"]].rename(
        columns={"number": "issue_number", "author": "issue_author", "created_at": "issue_created_at"}),
    on=["repo", "issue_number"])
early = cand["created_at"] < cand["issue_created_at"]
check("comment earlier than its issue", cand, early, "ignored for first response")
cand = cand[~early]
# first response = first comment by a human who is not the issue author
cand = cand[(cand["is_bot"] == 0) & (cand["author"] != cand["issue_author"])]
first = (cand.groupby(["repo", "issue_number"], as_index=False)["created_at"].min()
         .rename(columns={"issue_number": "number", "created_at": "first_response_at"}))
issues = issues.merge(first, on=["repo", "number"], how="left")
issues["first_response_hours"] = (issues["first_response_at"] - issues["created_at"]).dt.total_seconds() / 3600

# ---- pull requests ----
prs["labels_text"] = prs["labels"].apply(lambda l: "|".join(l))
prs["is_bot_author"] = bot_flag(prs).astype(int)
bad = prs["merged_at"] < prs["created_at"]
check("PR merged_at earlier than created_at", prs, bad, "merged_at set to missing")
prs.loc[bad, "merged_at"] = pd.NaT
prs["merged"] = prs["merged_at"].notna().astype(int)
prs["days_to_merge"] = (prs["merged_at"] - prs["created_at"]).dt.total_seconds() / 86400

# ---- releases ----
for c in ["created_at", "published_at"]:
    releases[c] = pd.to_datetime(releases[c], utc=True)
draft = releases["draft"].fillna(False).astype(bool) | releases["published_at"].isna()
check("draft or unpublished release", releases, draft, "dropped")
releases = releases[~draft].reset_index(drop=True)
dup = releases.duplicated(["repo", "tag_name"])
check("duplicate release tag", releases, dup, "dropped")
releases = releases[~dup].sort_values(["repo", "published_at"]).reset_index(drop=True)
releases["gap_days"] = releases.groupby("repo")["published_at"].diff().dt.total_seconds() / 86400
releases["in_window"] = releases["published_at"].between(START, END).astype(int)

# ---------- final tables ----------
issues_out = issues[["repo", "number", "title", "state", "state_reason", "issue_type", "labels_text",
                     "author", "author_type", "is_bot_author", "author_association",
                     "created_at", "closed_at", "is_closed", "days_to_close",
                     "first_response_at", "first_response_hours",
                     "followup_days", "backlog_age_days", "comment_count", "assignees", "body_len"]]
prs_out = prs[["repo", "number", "title", "state", "labels_text", "author", "author_type",
               "is_bot_author", "created_at", "closed_at", "merged_at", "merged", "days_to_merge"]]
comments_out = comments.rename(columns={"id": "comment_id"})[
    ["comment_id", "repo", "issue_number", "author", "author_type", "author_association",
     "is_bot", "created_at"]]
releases_out = releases[["repo", "tag_name", "published_at", "prerelease", "in_window", "gap_days"]]
log_df = pd.DataFrame(log)


def to_text(df):
    out = df.copy()
    for c in out.columns:
        if pd.api.types.is_datetime64_any_dtype(out[c]):
            out[c] = out[c].dt.strftime("%Y-%m-%d %H:%M:%S")
        elif out[c].dtype == bool:
            out[c] = out[c].astype(int)
    return out


tables = {"issues": to_text(issues_out), "pull_requests": to_text(prs_out),
          "comments": to_text(comments_out), "releases": to_text(releases_out),
          "validation_log": log_df}

# ---------- LOAD: SQLite (rebuilt from scratch on every run) ----------
os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
if os.path.exists(DB_PATH):
    os.remove(DB_PATH)
con = sqlite3.connect(DB_PATH)
for name, df in tables.items():
    df.to_sql(name, con, index=False)
    if name != "validation_log":
        df.to_csv(os.path.join(CLEAN, name + ".csv"), index=False)
log_df.to_csv(os.path.join(DOCS, "validation_log.csv"), index=False)

run = pd.DataFrame([{
    "run_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    "snapshot_date": SNAPSHOT.strftime("%Y-%m-%d %H:%M"),
    "window_start": "2023-01-01", "window_end": "2025-12-31",
    **{"rows_" + k: len(v) for k, v in tables.items()}}])
run.to_sql("etl_run", con, index=False)

cur = con.cursor()
cur.execute("CREATE INDEX idx_issues_repo ON issues(repo, issue_type)")
cur.execute("CREATE INDEX idx_issues_key ON issues(repo, number)")
cur.execute("CREATE INDEX idx_comments_key ON comments(repo, issue_number)")
cur.execute("CREATE INDEX idx_prs_repo ON pull_requests(repo)")
con.commit()
con.close()

print("ETL finished. Snapshot date:", SNAPSHOT.strftime("%Y-%m-%d %H:%M"))
print(run.T)
print()
print("Validation (rows affected per check):")
print(log_df.pivot(index="check", columns="repo", values="rows_affected"))
