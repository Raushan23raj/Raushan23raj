"""Render a static GitHub contribution graph as light and dark SVG files.

Reads GITHUB_TOKEN and GITHUB_USER from the environment, or a JSON file of
weeks passed as the first argument (used for local testing).
"""
import json
import os
import sys
import urllib.request
from datetime import date

QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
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
    "light": {"bg": "none", "text": "#57606a", "cells": ["#ebedf0", "#9be9a8", "#40c463", "#30a14e", "#216e39"]},
    "dark": {"bg": "none", "text": "#9ca3af", "cells": ["#161b22", "#0e4429", "#006d32", "#26a641", "#39d353"]},
}
CELL, GAP, LEFT, TOP = 11, 3, 34, 30
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def fetch(login, token):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": login}}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.load(resp)
    return data["data"]["user"]["contributionsCollection"]["contributionCalendar"]


def render(calendar, theme):
    t = THEMES[theme]
    weeks = calendar["weeks"]
    step = CELL + GAP
    width = LEFT + len(weeks) * step + 10
    height = TOP + 7 * step + 28
    out = [
        f'<svg viewBox="0 0 {width} {height}" width="{width}" height="{height}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="GitHub contribution graph">',
        f'<style>text{{font:10px -apple-system,Segoe UI,Helvetica,Arial,sans-serif;fill:{t["text"]}}}</style>',
    ]
    last_month = None
    for i, week in enumerate(weeks):
        days = week["contributionDays"]
        if not days:
            continue
        month = int(days[0]["date"][5:7])
        if month != last_month and (i == 0 or days[0]["date"][8:10] <= "07"):
            out.append(f'<text x="{LEFT + i * step}" y="{TOP - 10}">{MONTHS[month - 1]}</text>')
            last_month = month
        for d in days:
            weekday = date.fromisoformat(d["date"]).isoweekday() % 7
            level = LEVELS.index(d["contributionLevel"])
            out.append(
                f'<rect x="{LEFT + i * step}" y="{TOP + weekday * step}" width="{CELL}" height="{CELL}" rx="2" fill="{t["cells"][level]}"/>'
            )
    for label, row in (("Mon", 1), ("Wed", 3), ("Fri", 5)):
        out.append(f'<text x="0" y="{TOP + row * step + 9}">{label}</text>')
    out.append(f'<text x="{LEFT}" y="{height - 8}">{calendar["totalContributions"]} contributions in the last year</text>')
    out.append("</svg>")
    return "\n".join(out)


def main():
    if len(sys.argv) > 1:
        with open(sys.argv[1]) as f:
            calendar = json.load(f)
    else:
        calendar = fetch(os.environ["GITHUB_USER"], os.environ["GITHUB_TOKEN"])
    os.makedirs("dist", exist_ok=True)
    for theme in THEMES:
        name = "contribution-graph.svg" if theme == "light" else "contribution-graph-dark.svg"
        with open(os.path.join("dist", name), "w") as f:
            f.write(render(calendar, theme))


if __name__ == "__main__":
    main()
