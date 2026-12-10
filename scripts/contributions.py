#!/usr/bin/env python3
"""Validate, render, and refresh the Git-owned public GitHub contribution snapshot."""
from __future__ import annotations

import argparse
import json
import os
import re
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
USER = "FuTseYi"
API = "https://api.github.com/graphql"
SNAPSHOT = ROOT / "contributions.json"
OUTPUT = ROOT / "_site/contributions.json"
START = "<!-- CONTRIBUTIONS:START -->"
END = "<!-- CONTRIBUTIONS:END -->"
REPO_NAME = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\Z")
EXCLUDED_REPOSITORIES = {"futseyi/futseyi.github.io", "futseyi/futseyi"}

YEARS_QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection { contributionYears }
  }
}
"""

# The latest contribution per repository and category is enough for the existing cards.
# GitHub bounds the number of repositories per collection; incomplete windows are split.
COLLECTION_QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      totalRepositoriesWithContributedCommits
      totalRepositoriesWithContributedPullRequests
      totalRepositoriesWithContributedIssues
      totalRepositoriesWithContributedPullRequestReviews
      totalRepositoryContributions
      commitContributionsByRepository(maxRepositories: 100) {
        repository { nameWithOwner visibility isFork description primaryLanguage { name } }
        contributions(first: 1, orderBy: {field: OCCURRED_AT, direction: DESC}) {
          nodes { occurredAt }
        }
      }
      pullRequestContributionsByRepository(maxRepositories: 100) {
        repository { nameWithOwner visibility isFork description primaryLanguage { name } }
        contributions(first: 1, orderBy: {direction: DESC}) {
          nodes { occurredAt }
        }
      }
      issueContributionsByRepository(maxRepositories: 100) {
        repository { nameWithOwner visibility isFork description primaryLanguage { name } }
        contributions(first: 1, orderBy: {direction: DESC}) {
          nodes { occurredAt }
        }
      }
      pullRequestReviewContributionsByRepository(maxRepositories: 100) {
        repository { nameWithOwner visibility isFork description primaryLanguage { name } }
        contributions(first: 1, orderBy: {direction: DESC}) {
          nodes { occurredAt }
        }
      }
      repositoryContributions(first: 100) {
        nodes {
          occurredAt
          repository { nameWithOwner visibility isFork description primaryLanguage { name } }
        }
      }
    }
  }
}
"""

KINDS = (
    ("commitContributionsByRepository", "totalRepositoriesWithContributedCommits", "Commit"),
    ("pullRequestContributionsByRepository", "totalRepositoriesWithContributedPullRequests", "Pull request"),
    ("issueContributionsByRepository", "totalRepositoriesWithContributedIssues", "Issue"),
    ("pullRequestReviewContributionsByRepository",
     "totalRepositoriesWithContributedPullRequestReviews", "Review"),
)


def timestamp(value):
    if not isinstance(value, str):
        raise ValueError("Contribution timestamp must be a string")
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("Contribution timestamp requires a timezone")
    return dt.astimezone(timezone.utc)


def valid_name(name):
    return (isinstance(name, str) and bool(REPO_NAME.fullmatch(name))
            and name.lower() not in EXCLUDED_REPOSITORIES
            and not any(part in (".", "..") for part in name.split("/")))


def validate_snapshot(snapshot):
    """Reject missing, malformed, duplicate, and future-dated records."""
    if not isinstance(snapshot, dict) or not isinstance(snapshot.get("entries"), list):
        raise ValueError("Invalid contribution snapshot")
    now = datetime.now(timezone.utc)
    if timestamp(snapshot.get("updated_at")) > now:
        raise ValueError("Future contribution snapshot timestamp")
    names = set()
    for item in snapshot["entries"]:
        if not isinstance(item, dict) or not valid_name(item.get("name")):
            raise ValueError("Invalid or excluded contribution repository")
        key = item["name"].lower()
        if key in names:
            raise ValueError("Duplicate contribution repository")
        names.add(key)
        if timestamp(item.get("date")) > now:
            raise ValueError("Future contribution date")
        for field in ("activity", "description", "language"):
            if not isinstance(item.get(field), str):
                raise ValueError(f"Invalid contribution {field}")
    return snapshot


def render(snapshot):
    validate_snapshot(snapshot)
    rows = []
    for entry in snapshot["entries"]:
        name = entry["name"]
        dt = timestamp(entry["date"])
        description = f'<p>{escape(entry["description"])}</p>' if entry["description"] else ""
        tags = " · ".join(escape(value) for value in (entry["activity"], entry["language"]) if value)
        rows.append(
            f'<article class="project-item"><time class="contribution-date" datetime="{dt.date().isoformat()}">{dt:%Y.%m.%d}</time><div>'
            f'<h3><a href="https://github.com/{name}" target="_blank" rel="noopener noreferrer">'
            f'{escape(name)} <span class="link-arrow" aria-hidden="true"></span></a></h3>'
            f'{description}<div class="project-tags"><span>{tags}</span></div></div></article>'
        )
    if not rows:
        rows.append('<p class="section-lead">No verified public contributions available.</p>')
    updated = timestamp(snapshot["updated_at"])
    rows.append(f'<p class="activity-note">Activity snapshot · {updated:%Y.%m.%d} UTC</p>')
    return "\n".join(rows)


def render_site():
    """Render the tracked snapshot into _site/index.html without network access."""
    snapshot = validate_snapshot(json.loads(SNAPSHOT.read_text(encoding="utf-8")))
    page = ROOT / "_site/index.html"
    html = page.read_text(encoding="utf-8")
    if html.count(START) != 1 or html.count(END) != 1:
        raise ValueError("Missing or duplicate contributions slot")
    html = re.sub(re.escape(START) + r".*?" + re.escape(END),
                  lambda _: START + "\n" + render(snapshot) + "\n" + END, html, flags=re.S)
    page.write_text(html, encoding="utf-8")
    OUTPUT.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Rendered {len(snapshot['entries'])} public contribution repositories.")


def query(document, **variables):
    """One authenticated GitHub API transport; no token in published assets."""
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise ValueError("GITHUB_TOKEN is required for official contribution history")
    request = Request(API, data=json.dumps({"query": document, "variables": variables}).encode(),
                      headers={"Authorization": "Bearer " + token,
                               "Content-Type": "application/json",
                               "Accept": "application/vnd.github+json",
                               "User-Agent": "FuTseYi-homepage"})
    with urlopen(request, timeout=30) as response:
        result = json.load(response)
    if result.get("errors"):
        raise ValueError("GitHub GraphQL: " + result["errors"][0].get("message", "query failed"))
    return result["data"]["user"]


def contribution(repo, date, activity):
    if not repo or repo.get("visibility") != "PUBLIC":
        return None
    # Creating a fork is not an authored contribution by itself.
    if activity == "Repository" and repo.get("isFork"):
        return None
    name = repo.get("nameWithOwner")
    if not valid_name(name):
        return None
    return {"name": name, "date": date, "activity": activity,
            "description": repo.get("description") or "",
            "language": (repo.get("primaryLanguage") or {}).get("name") or ""}


def merge(groups, now=None):
    """One latest personal contribution per repository, with no age or count cap."""
    now = now or datetime.now(timezone.utc)
    by_name = {}
    for entry in groups:
        name = entry.get("name")
        if not valid_name(name):
            continue
        dt = timestamp(entry["date"])
        if dt > now:
            continue
        key = name.lower()
        if key not in by_name or timestamp(by_name[key]["date"]) < dt:
            by_name[key] = dict(entry)
    return sorted(by_name.values(),
                  key=lambda entry: (timestamp(entry["date"]), entry["name"].lower()),
                  reverse=True)


def windows(year, now):
    """A calendar year may be 366 days; split it into <=365-day API windows."""
    start = datetime(year, 1, 1, tzinfo=timezone.utc)
    finish = min(datetime(year + 1, 1, 1, tzinfo=timezone.utc) - timedelta(seconds=1), now)
    while start <= finish:
        end = min(start + timedelta(days=365) - timedelta(seconds=1), finish)
        yield start, end
        start = end + timedelta(seconds=1)


def collection(start, end):
    data = query(COLLECTION_QUERY, login=USER, **{"from": start.isoformat(), "to": end.isoformat()})
    rows = data["contributionsCollection"]
    overflow = any(rows[total] > len(rows[field]) for field, total, _ in KINDS)
    overflow |= rows["totalRepositoryContributions"] > len(rows["repositoryContributions"]["nodes"])
    if overflow:
        if end - start < timedelta(days=1):
            raise ValueError("GitHub contribution repository limit exceeded within one day")
        midpoint = start + (end - start) / 2
        return collection(start, midpoint) + collection(midpoint + timedelta(seconds=1), end)

    entries = []
    for field, _, label in KINDS:
        for group in rows[field]:
            nodes = group["contributions"]["nodes"]
            if nodes:
                entry = contribution(group["repository"], nodes[0]["occurredAt"], label)
                if entry:
                    entries.append(entry)
    for node in rows["repositoryContributions"]["nodes"]:
        if node:
            entry = contribution(node["repository"], node["occurredAt"], "Repository")
            if entry:
                entries.append(entry)
    return entries


def collect(now=None):
    now = now or datetime.now(timezone.utc)
    user = query(YEARS_QUERY, login=USER)
    years = sorted(set(user["contributionsCollection"]["contributionYears"]))
    entries = []
    for year in years:
        if year <= now.year:
            for start, end in windows(year, now):
                entries.extend(collection(start, end))
    return {"updated_at": now.isoformat(), "entries": merge(entries, now)}


def refresh_snapshot():
    """Refresh tracked contributions.json via GraphQL without losing history."""
    previous = validate_snapshot(json.loads(SNAPSHOT.read_text(encoding="utf-8")))
    fresh = collect()
    if not fresh["entries"]:
        raise RuntimeError("Refusing empty GraphQL contribution response")
    entries = merge(previous["entries"] + fresh["entries"])
    if entries == previous["entries"]:
        print("Contribution history unchanged")
        return
    fresh["entries"] = entries
    validate_snapshot(fresh)
    SNAPSHOT.write_text(json.dumps(fresh, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Updated contribution history: {len(fresh['entries'])} repositories")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--render", action="store_true", help="Render tracked snapshot into _site/index.html")
    action.add_argument("--refresh", action="store_true", help="Refresh tracked contributions.json via GitHub GraphQL")
    args = parser.parse_args()
    if args.render:
        render_site()
    else:
        refresh_snapshot()


if __name__ == "__main__":
    main()
