#!/usr/bin/env python3
"""Generate profile stats SVGs using GitHub's authenticated API."""

from __future__ import annotations

import html
import json
import os
import urllib.parse
import urllib.request
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

USERNAME = "AhmedHossam777"
API_URL = "https://api.github.com"
GRAPHQL_URL = "https://api.github.com/graphql"
LANGUAGE_COLORS = (
    "#3178c6",
    "#f1e05a",
    "#3572a5",
    "#00add8",
    "#e34c26",
    "#563d7c",
    "#b07219",
    "#4f5d95",
)


def request_json(url: str, token: str, payload: dict | None = None) -> object:
    data = json.dumps(payload).encode() if payload is not None else None
    request = urllib.request.Request(
        url,
        data=data,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "User-Agent": "profile-stats-generator",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def get_public_contribution_stats(token: str, created_at: str) -> dict[str, int]:
    query = """
    query($login: String!, $from: DateTime!, $to: DateTime!) {
      user(login: $login) {
        contributionsCollection(from: $from, to: $to) {
          contributionCalendar {
            totalContributions
            weeks {
              contributionDays { date contributionCount }
            }
          }
        }
      }
    }
    """
    start = datetime.fromisoformat(created_at.replace("Z", "+00:00")).date()
    end = datetime.now(timezone.utc).date()
    contribution_days: dict[str, int] = {}
    total_contributions = 0

    while start <= end:
        window_end = min(start + timedelta(days=179), end)
        result = request_json(
            GRAPHQL_URL,
            token,
            {
                "query": query,
                "variables": {
                    "login": USERNAME,
                    "from": datetime.combine(start, time.min, timezone.utc).isoformat(),
                    "to": datetime.combine(window_end, time.max, timezone.utc).isoformat(),
                },
            },
        )
        if result.get("errors"):
            raise RuntimeError(f"GitHub GraphQL request failed: {result['errors']}")
        user = result.get("data", {}).get("user")
        if user is None:
            raise RuntimeError(f"GitHub user {USERNAME} was not found")
        collection = user["contributionsCollection"]
        calendar = collection["contributionCalendar"]
        total_contributions += calendar["totalContributions"]
        for week in calendar["weeks"]:
            for day in week["contributionDays"]:
                contribution_date = date.fromisoformat(day["date"])
                if start <= contribution_date <= window_end:
                    contribution_days[day["date"]] = day["contributionCount"]
        start = window_end + timedelta(days=1)

    current_streak, longest_streak = calculate_streaks(contribution_days, end)
    return {
        "contributions": total_contributions,
        "current_streak": current_streak,
        "longest_streak": longest_streak,
    }


def calculate_streaks(contribution_days: dict[str, int], today: date) -> tuple[int, int]:
    counts = {date.fromisoformat(day): count for day, count in contribution_days.items()}
    first_day = min(counts, default=today)
    longest_streak = 0
    streak = 0
    current_day = first_day
    while current_day <= today:
        if counts.get(current_day, 0):
            streak += 1
            longest_streak = max(longest_streak, streak)
        else:
            streak = 0
        current_day += timedelta(days=1)

    current_streak = 0
    current_day = today if counts.get(today, 0) else today - timedelta(days=1)
    while counts.get(current_day, 0):
        current_streak += 1
        current_day -= timedelta(days=1)

    return current_streak, longest_streak


def get_public_repositories(token: str) -> list[dict]:
    repositories = []
    page = 1
    while True:
        result = request_json(
            f"{API_URL}/users/{USERNAME}/repos?visibility=public&per_page=100&page={page}",
            token,
        )
        if not result:
            break
        repositories.extend(
            repository
            for repository in result
            if not repository["fork"] and not repository["private"]
        )
        if len(result) < 100:
            break
        page += 1
    return repositories


def get_language_totals(token: str, repositories: list[dict]) -> dict[str, int]:
    totals: dict[str, int] = {}
    for repository in repositories:
        owner, name = repository["full_name"].split("/", maxsplit=1)
        path = f"/repos/{urllib.parse.quote(owner)}/{urllib.parse.quote(name)}/languages"
        languages = request_json(f"{API_URL}{path}", token)
        for language, byte_count in languages.items():
            totals[language] = totals.get(language, 0) + byte_count
    return totals


def render_stats_svg(stats: dict[str, int], updated: str) -> str:
    metrics = (
        ("Contributions", stats["contributions"]),
        ("Current streak", stats["current_streak"]),
        ("Longest streak", stats["longest_streak"]),
    )
    sections = []
    column_width = 740 / len(metrics)
    for index, (label, value) in enumerate(metrics):
        center = 20 + column_width * (index + 0.5)
        sections.append(
            f'<text x="{center:.1f}" y="96" text-anchor="middle" '
            f'class="value">{value:,}</text>'
            f'<text x="{center:.1f}" y="123" text-anchor="middle" '
            f'class="label">{html.escape(label)}</text>'
        )
        if index:
            x = 20 + column_width * index
            sections.append(f'<path d="M{x:.1f} 65v72" class="divider"/>')
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="780" height="178" viewBox="0 0 780 178" role="img" aria-labelledby="title description">
  <title id="title">GitHub stats for {html.escape(USERNAME)}</title>
  <desc id="description">{stats["contributions"]:,} GitHub contributions, a current streak of {stats["current_streak"]} days, and a longest streak of {stats["longest_streak"]} days. Updated {html.escape(updated)} UTC.</desc>
  <style>
    .card {{ fill: #101820; stroke: #293b46; }}
    .title {{ fill: #edf5f9; font: 600 18px -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }}
    .value {{ fill: #edf5f9; font: 700 25px -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }}
    .label {{ fill: #57e5b4; font: 13px -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }}
    .footer {{ fill: #98aab9; font: 11px -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }}
    .divider {{ stroke: #293b46; }}
  </style>
  <rect x="0.5" y="0.5" width="779" height="177" rx="16" class="card"/>
  <text x="20" y="35" class="title">GitHub Activity</text>
  {''.join(sections)}
  <text x="20" y="158" class="footer">Updated {html.escape(updated)} UTC · Contribution data from GitHub</text>
</svg>
"""


def render_languages_svg(languages: dict[str, int], updated: str) -> str:
    top_languages = sorted(languages.items(), key=lambda item: item[1], reverse=True)[:6]
    total_bytes = sum(languages.values())
    if not top_languages or not total_bytes:
        raise RuntimeError("No language data found in public repositories")

    rows = []
    for index, (language, count) in enumerate(top_languages):
        y = 81 + index * 29
        percentage = count / total_bytes * 100
        color = LANGUAGE_COLORS[index % len(LANGUAGE_COLORS)]
        rows.append(
            f'<text x="20" y="{y}" class="label">{html.escape(language)}</text>'
            f'<rect x="155" y="{y - 12}" width="270" height="9" rx="4.5" class="track"/>'
            f'<rect x="155" y="{y - 12}" width="{270 * percentage / 100:.2f}" '
            f'height="9" rx="4.5" fill="{color}"/>'
            f'<text x="500" y="{y}" text-anchor="end" class="label">{percentage:.1f}%</text>'
        )

    height = 81 + len(top_languages) * 29
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="520" height="{height}" viewBox="0 0 520 {height}" role="img" aria-labelledby="title description">
  <title id="title">Top programming languages for {html.escape(USERNAME)}</title>
  <desc id="description">Languages ranked by bytes across public, non-fork repositories. Updated {html.escape(updated)} UTC.</desc>
  <style>
    .card {{ fill: #fff; stroke: #d0d7de; }}
    .title {{ fill: #1f2328; font: 600 18px -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }}
    .label {{ fill: #57606a; font: 13px -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }}
    .track {{ fill: #eaeef2; }}
  </style>
  <rect x="0.5" y="0.5" width="519" height="{height - 1}" rx="10" class="card"/>
  <text x="20" y="35" class="title">Top Programming Languages</text>
  {''.join(rows)}
</svg>
"""


def main() -> None:
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise RuntimeError("GITHUB_TOKEN is required to generate profile stats")

    user = request_json(f"{API_URL}/users/{USERNAME}", token)
    contributions = get_public_contribution_stats(token, user["created_at"])
    repositories = get_public_repositories(token)
    languages = get_language_totals(token, repositories)
    updated = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    output = Path(__file__).resolve().parents[1] / "assets"
    output.mkdir(parents=True, exist_ok=True)
    (output / "github-stats.svg").write_text(
        render_stats_svg(contributions, updated), encoding="utf-8"
    )
    (output / "top-langs.svg").write_text(
        render_languages_svg(languages, updated), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
