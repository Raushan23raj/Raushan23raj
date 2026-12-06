"""Render a GitHub-style contribution graph and activity overview as SVG.

Writes a light and a dark file into dist/. Reads GITHUB_TOKEN and GITHUB_USER
from the environment, or a JSON file passed as the first argument (testing).
"""
import json
import os
import sys
import urllib.request
from datetime import date
from html import escape

QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      totalCommitContributions
      totalIssueContributions
      totalPullRequestContributions
      totalPullRequestReviewContributions
      commitContributionsByRepository(maxRepositories: 100) {
        repository { nameWithOwner }
        contributions { totalCount }
      }
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionLevel } }
      }
    }
  }
}
"""

LEVELS = ["NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE"]
THEMES = {
    "light": {
        "text": "#1f2328", "muted": "#57606a", "border": "#d0d7de", "link": "#0969da",
        "accent": "#216e39", "fill": "#9be9a8",
        "cells": ["#ebedf0", "#9be9a8", "#40c463", "#30a14e", "#216e39"],
    },
    "dark": {
        "text": "#e6edf3", "muted": "#9ca3af", "border": "#30363d", "link": "#58a6ff",
        "accent": "#39d353", "fill": "#26a641",
        "cells": ["#161b22", "#0e4429", "#006d32", "#26a641", "#39d353"],
    },
}
CELL, GAP, LEFT = 11, 3, 44
STEP = CELL + GAP
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
FONT = "-apple-system,'Segoe UI',Helvetica,Arial,sans-serif"


def fetch(login, token):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": login}}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.load(resp)
    c = data["data"]["user"]["contributionsCollection"]
    repos = sorted(
        c["commitContributionsByRepository"],
        key=lambda r: r["contributions"]["totalCount"],
        reverse=True,
    )
    return {
        "calendar": c["contributionCalendar"],
        "stats": {
            "commits": c["totalCommitContributions"],
            "issues": c["totalIssueContributions"],
            "pulls": c["totalPullRequestContributions"],
            "reviews": c["totalPullRequestReviewContributions"],
            "repos": [r["repository"]["nameWithOwner"] for r in repos],
        },
    }


def radar(t, cx, cy, radius, stats):
    values = {
        "top": ("Code review", stats["reviews"]),
        "right": ("Issues", stats["issues"]),
        "bottom": ("Pull requests", stats["pulls"]),
        "left": ("Commits", stats["commits"]),
    }
    total = sum(v for _, v in values.values())
    pct = {k: (v / total * 100 if total else 0) for k, (_, v) in values.items()}
    biggest = max(pct.values()) or 1
    reach = {k: max(radius * pct[k] / biggest, 3) for k in pct}
    pts = [
        (cx, cy - reach["top"]),
        (cx + reach["right"], cy),
        (cx, cy + reach["bottom"]),
        (cx - reach["left"], cy),
    ]
    poly = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    out = [
        f'<line x1="{cx - radius}" y1="{cy}" x2="{cx + radius}" y2="{cy}" stroke="{t["accent"]}" stroke-width="1.5"/>',
        f'<line x1="{cx}" y1="{cy - radius}" x2="{cx}" y2="{cy + radius}" stroke="{t["accent"]}" stroke-width="1.5"/>',
        f'<polygon points="{poly}" fill="{t["fill"]}" fill-opacity="0.6" stroke="{t["accent"]}" stroke-width="1.5"/>',
    ]
    for x, y in pts:
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3" fill="{t["bg"]}" stroke="{t["accent"]}" stroke-width="1.5"/>')

    def label(x, y, key, anchor):
        name = values[key][0]
        out.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" class="m">{pct[key]:.0f}%</text>')
        out.append(f'<text x="{x}" y="{y + 14}" text-anchor="{anchor}" class="m">{name}</text>')

    label(cx, cy - radius - 34, "top", "middle")
    label(cx, cy + radius + 18, "bottom", "middle")
    label(cx - radius - 16, cy - 7, "left", "end")
    label(cx + radius + 16, cy - 7, "right", "start")
    return out


def render(data, theme):
    t = dict(THEMES[theme], bg="#ffffff" if theme == "light" else "#0d1117")
    calendar, stats = data["calendar"], data["stats"]
    weeks = calendar["weeks"]
    grid_w = len(weeks) * STEP
    width = LEFT + grid_w + 20
    box_top = 40
    grid_top = box_top + 40
    grid_bottom = grid_top + 7 * STEP
    legend_y = grid_bottom + 22
    divider_y = legend_y + 20
    overview_y = divider_y + 34
    radius = 62
    cy = divider_y + 36 + 34 + radius
    cx = round(width * 0.72)
    height = cy + radius + 56

    out = [
        f'<svg viewBox="0 0 {width} {height}" width="{width}" height="{height}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="GitHub contribution graph and activity overview">',
        f'<style>text{{font-family:{FONT};fill:{t["text"]}}} .m{{font-size:12px;fill:{t["muted"]}}} .s{{font-size:12px;fill:{t["muted"]}}} .h{{font-size:16px}} .b{{font-size:14px}} .l{{font-size:14px;font-weight:600;fill:{t["link"]}}}</style>',
        f'<text x="2" y="22" class="h">{calendar["totalContributions"]:,} contributions in the last year</text>',
        f'<rect x="0.5" y="{box_top}" width="{width - 1}" height="{height - box_top - 1}" rx="6" fill="{t["bg"]}" stroke="{t["border"]}"/>',
    ]

    last_month = None
    for i, week in enumerate(weeks):
        days = week["contributionDays"]
        if not days:
            continue
        month = int(days[0]["date"][5:7])
        if month != last_month and (i == 0 or int(days[0]["date"][8:10]) <= 7):
            out.append(f'<text x="{LEFT + i * STEP}" y="{grid_top - 8}" class="s">{MONTHS[month - 1]}</text>')
            last_month = month
        for d in days:
            weekday = date.fromisoformat(d["date"]).isoweekday() % 7
            level = LEVELS.index(d["contributionLevel"])
            out.append(
                f'<rect x="{LEFT + i * STEP}" y="{grid_top + weekday * STEP}" width="{CELL}" height="{CELL}" rx="2" fill="{t["cells"][level]}"/>'
            )
    for label, row in (("Mon", 1), ("Wed", 3), ("Fri", 5)):
        out.append(f'<text x="18" y="{grid_top + row * STEP + 10}" class="s">{label}</text>')

    legend_right = LEFT + grid_w
    out.append(f'<text x="{legend_right - 5 * STEP - 48}" y="{legend_y}" text-anchor="end" class="s">Less</text>')
    for i in range(5):
        out.append(
            f'<rect x="{legend_right - (5 - i) * STEP - 40}" y="{legend_y - 10}" width="{CELL}" height="{CELL}" rx="2" fill="{t["cells"][i]}"/>'
        )
    out.append(f'<text x="{legend_right - 32}" y="{legend_y}" class="s">More</text>')

    out.append(f'<line x1="1" y1="{divider_y}" x2="{width - 1}" y2="{divider_y}" stroke="{t["border"]}"/>')
    out.append(f'<text x="22" y="{overview_y}" class="b">Activity overview</text>')

    repos = stats["repos"]
    y = overview_y + 40
    if repos:
        out.append(f'<text x="22" y="{y}" class="b">Contributed to</text>')
        for name in repos[:3]:
            y += 22
            out.append(f'<text x="22" y="{y}" class="l">{escape(name)}</text>')
        if len(repos) > 3:
            y += 22
            out.append(f'<text x="22" y="{y}" class="b">and {len(repos) - 3} other repositories</text>')

    out.append(f'<line x1="{round(width * 0.5)}" y1="{divider_y + 24}" x2="{round(width * 0.5)}" y2="{height - 24}" stroke="{t["border"]}"/>')
    out.extend(radar(t, cx, cy, radius, stats))
    out.append("</svg>")
    return "\n".join(out)


def main():
    if len(sys.argv) > 1:
        with open(sys.argv[1]) as f:
            data = json.load(f)
    else:
        data = fetch(os.environ["GITHUB_USER"], os.environ["GITHUB_TOKEN"])
    os.makedirs("dist", exist_ok=True)
    for theme in THEMES:
        name = "contribution-graph.svg" if theme == "light" else "contribution-graph-dark.svg"
        with open(os.path.join("dist", name), "w") as f:
            f.write(render(data, theme))


if __name__ == "__main__":
    main()
