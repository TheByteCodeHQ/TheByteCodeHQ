#!/usr/bin/env python3
"""Generate self-hosted GitHub stats cards (SVG) so the profile README does not
depend on any third-party image service.

Writes:
  assets/github-stats.svg
  assets/top-languages.svg

Uses only the Python standard library and the public GitHub REST API.
Set GH_TOKEN (or GITHUB_TOKEN) to avoid anonymous rate limits.
"""
import json
import os
import sys
import urllib.error
import urllib.request
from html import escape

USER = os.environ.get("PROFILE_USER", "TheByteCodeHQ")
TOKEN = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
OUT = os.environ.get("OUT_DIR", "assets")

# Tokyo Night palette
BG, BORDER = "#1a1b27", "#2a2b3d"
TITLE, TEXT, ICON, MUTED = "#70a5fd", "#a9b1d6", "#38bdae", "#6b7394"
FONT = "'Segoe UI', Ubuntu, 'Helvetica Neue', Arial, sans-serif"

LANG_COLORS = {
    "Java": "#b07219", "Python": "#3572A5", "TypeScript": "#3178c6", "JavaScript": "#f1e05a",
    "HTML": "#e34c26", "CSS": "#563d7c", "SCSS": "#c6538c", "Shell": "#89e051", "Dockerfile": "#384d54",
    "Gherkin": "#5B2063", "Go": "#00ADD8", "C#": "#178600", "Kotlin": "#A97BFF", "Groovy": "#4298b8",
    "HCL": "#844FBA", "Makefile": "#427819", "PowerShell": "#012456", "Batchfile": "#C1F12E",
}
FALLBACK_COLORS = ["#7aa2f7", "#bb9af7", "#7dcfff", "#e0af68", "#9ece6a", "#f7768e", "#ff9e64"]


def api(path, accept="application/vnd.github+json"):
    req = urllib.request.Request(
        f"https://api.github.com{path}",
        headers={"Accept": accept, "User-Agent": "profile-stats-generator",
                 **({"Authorization": f"Bearer {TOKEN}"} if TOKEN else {})},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def paged(path):
    page, out = 1, []
    sep = "&" if "?" in path else "?"
    while True:
        chunk = api(f"{path}{sep}per_page=100&page={page}")
        out += chunk
        if len(chunk) < 100:
            return out
        page += 1


def fmt(n):
    return f"{n/1000:.1f}k".replace(".0k", "k") if n >= 1000 else str(n)


def card(width, height, title, body):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
        f'role="img" aria-label="{escape(title)}">\n'
        f'<rect x="0.5" y="0.5" rx="6" width="{width-1}" height="{height-1}" fill="{BG}" stroke="{BORDER}"/>\n'
        f'<text x="24" y="34" font-family="{FONT}" font-size="18" font-weight="600" fill="{TITLE}">{escape(title)}</text>\n'
        f'{body}</svg>\n'
    )


def stats_svg(user, repos, commits):
    own = [r for r in repos if not r["fork"]]
    stars = sum(r["stargazers_count"] for r in own)
    forks = sum(r["forks_count"] for r in own)
    rows = [
        ("Public repositories", len(own)),
        ("Total stars earned", stars),
        ("Total forks", forks),
        ("Followers", user["followers"]),
    ]
    if commits is not None:
        rows.append(("Commits (public)", commits))
    body = ""
    for i, (label, value) in enumerate(rows):
        y = 70 + i * 28
        body += (
            f'<circle cx="32" cy="{y-5}" r="4" fill="{ICON}"/>\n'
            f'<text x="46" y="{y}" font-family="{FONT}" font-size="14" fill="{TEXT}">{escape(label)}</text>\n'
            f'<text x="426" y="{y}" font-family="{FONT}" font-size="14" font-weight="600" fill="{TEXT}" text-anchor="end">{fmt(value)}</text>\n'
        )
    height = 70 + len(rows) * 28 + 4
    return card(450, height, f"{user.get('name') or user['login']}'s GitHub Stats", body)


def langs_svg(totals):
    items = sorted(totals.items(), key=lambda kv: kv[1], reverse=True)
    top, rest = items[:6], sum(v for _, v in items[6:])
    if rest:
        top.append(("Other", rest))
    total = sum(v for _, v in top) or 1
    bar_x, bar_w = 24, 252
    body, x = "", bar_x
    # stacked bar with rounded ends
    body += f'<clipPath id="bar"><rect x="{bar_x}" y="52" width="{bar_w}" height="10" rx="5"/></clipPath>\n<g clip-path="url(#bar)">\n'
    colors = []
    for i, (name, v) in enumerate(top):
        c = LANG_COLORS.get(name, FALLBACK_COLORS[i % len(FALLBACK_COLORS)]) if name != "Other" else MUTED
        colors.append(c)
        w = bar_w * v / total
        body += f'<rect x="{x:.2f}" y="52" width="{w+0.5:.2f}" height="10" fill="{c}"/>\n'
        x += w
    body += "</g>\n"
    for i, ((name, v), c) in enumerate(zip(top, colors)):
        y = 90 + i * 22
        body += (
            f'<circle cx="31" cy="{y-4}" r="5" fill="{c}"/>\n'
            f'<text x="45" y="{y}" font-family="{FONT}" font-size="13" fill="{TEXT}">{escape(name)}</text>\n'
            f'<text x="276" y="{y}" font-family="{FONT}" font-size="13" fill="{MUTED}" text-anchor="end">{100*v/total:.1f}%</text>\n'
        )
    return card(300, 90 + len(top) * 22 + 6, "Most Used Languages", body)


def main():
    user = api(f"/users/{USER}")
    repos = paged(f"/users/{USER}/repos?type=owner")
    totals = {}
    for r in repos:
        if r["fork"] or r["archived"]:
            continue
        try:
            for lang, n in api(f"/repos/{USER}/{r['name']}/languages").items():
                totals[lang] = totals.get(lang, 0) + n
        except urllib.error.URLError as e:
            print(f"skip languages for {r['name']}: {e}", file=sys.stderr)
    commits = None
    try:
        commits = api(f"/search/commits?q=author:{USER}&per_page=1",
                      accept="application/vnd.github.cloak-preview+json")["total_count"]
    except Exception as e:  # search is optional
        print(f"commit count unavailable: {e}", file=sys.stderr)
    if not totals:
        sys.exit("no language data; refusing to overwrite existing cards")
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "github-stats.svg"), "w", encoding="utf-8") as f:
        f.write(stats_svg(user, repos, commits))
    with open(os.path.join(OUT, "top-languages.svg"), "w", encoding="utf-8") as f:
        f.write(langs_svg(totals))
    print("cards written to", OUT)


if __name__ == "__main__":
    main()
