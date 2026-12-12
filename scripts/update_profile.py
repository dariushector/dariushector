#!/usr/bin/env python3
"""Sync live GitHub stats into assets/terminal-dark.svg and assets/terminal-light.svg."""

from __future__ import annotations

import datetime as dt
import html
import json
import os
import pathlib
import re
import sys
import urllib.error
import urllib.request

QUERY = """
query($login: String!) {
  user(login: $login) {
    repositories(
      ownerAffiliations: OWNER
      privacy: PUBLIC
      isFork: false
      first: 30
      orderBy: { field: PUSHED_AT, direction: DESC }
    ) {
      totalCount
      nodes {
        name
        pushedAt
      }
    }
    contributionsCollection {
      contributionCalendar {
        totalContributions
      }
    }
  }
}
"""


def fetch_stats(login: str, token: str) -> dict:
    payload = json.dumps({"query": QUERY, "variables": {"login": login}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": f"{login}-profile-updater",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if "errors" in data:
        raise RuntimeError(f"GraphQL error: {data['errors']}")
    return data["data"]["user"]


def format_pushed_date(iso_timestamp: str) -> str:
    parsed = dt.datetime.fromisoformat(iso_timestamp.replace("Z", "+00:00"))
    return parsed.strftime("%b %d")


def replace_text_by_id(svg: str, element_id: str, new_value: str) -> str:
    escaped = html.escape(new_value, quote=False)
    pattern = re.compile(
        rf'(<text\b[^>]*\bid="{re.escape(element_id)}"[^>]*>)(.*?)(</text>)',
        re.DOTALL,
    )
    updated, count = pattern.subn(rf"\g<1>{escaped}\g<3>", svg, count=1)
    if count != 1:
        raise ValueError(f'Expected 1 element with id="{element_id}", found {count}')
    return updated


def main() -> int:
    login = os.environ.get("GITHUB_USER", "dariushector")
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        print("GITHUB_TOKEN environment variable is required.", file=sys.stderr)
        return 1

    user = fetch_stats(login, token)
    repos = user["repositories"]
    repo_count = repos["totalCount"]
    contributions = user["contributionsCollection"]["contributionCalendar"]["totalContributions"]

    nodes = repos["nodes"] or []
    latest_node = next((r for r in nodes if r["name"].lower() != login.lower()), nodes[0] if nodes else None)

    repo_label = "repo" if repo_count == 1 else "repos"
    contrib_label = "contribution" if contributions == 1 else "contributions"
    activity_text = f"{repo_count} public {repo_label} · {contributions} {contrib_label}"

    if latest_node:
        repo_name = latest_node["name"]
        if len(repo_name) > 30:
            repo_name = repo_name[:29] + "…"
        latest_text = f"{repo_name} · {format_pushed_date(latest_node['pushedAt'])}"
    else:
        latest_text = "—"

    today = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
    synced_text = f"synced {today} · exit 0"

    repo_root = pathlib.Path(__file__).resolve().parent.parent
    for filename in ("terminal-dark.svg", "terminal-light.svg"):
        path = repo_root / "assets" / filename
        svg = path.read_text(encoding="utf-8")
        svg = replace_text_by_id(svg, "stat-activity", activity_text)
        svg = replace_text_by_id(svg, "stat-latest", latest_text)
        svg = replace_text_by_id(svg, "stat-synced", synced_text)
        path.write_text(svg, encoding="utf-8")
        print(f"Updated {path.relative_to(repo_root)}: {activity_text} | {latest_text}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
