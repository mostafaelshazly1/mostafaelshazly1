import json
import os
import sys
import urllib.request
from datetime import datetime, timezone

USERNAME = os.environ.get("GITHUB_USERNAME", "mostafaelshazly1")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
OUT_DIR = os.environ.get("OUT_DIR", "dist")

QUERY = """
query($login: String!) {
  user(login: $login) {
    owned: repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      totalCount
      nodes {
        nameWithOwner
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node {
              name
              color
            }
          }
        }
      }
    }
    contributed: repositoriesContributedTo(first: 100, contributionTypes: [COMMIT, PULL_REQUEST], privacy: PUBLIC) {
      nodes {
        nameWithOwner
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node {
              name
              color
            }
          }
        }
      }
    }
    contributionsCollection {
      totalCommitContributions
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            contributionCount
            date
          }
        }
      }
    }
  }
}
"""

LANG_COLORS = {
    "C / C++": "#F43F5E",
    "VHDL": "#A78BFA",
    "Verilog": "#38BDF8",
    "Python": "#3B82F6",
    "JavaScript": "#FACC15",
    "TypeScript": "#3178C6",
    "Assembly": "#D97706",
    "HTML": "#F97316",
    "CSS": "#EC4899",
    "C#": "#22C55E",
    "Shell": "#10B981",
    "Tcl": "#EAB308",
}

EXCLUDE_LANGS = {"Stata", "HLASM", "Batchfile", "PLpgSQL", "Makefile", "CMake"}


def fetch_github_data():
    payload = json.dumps({"query": QUERY, "variables": {"login": USERNAME}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Content-Type": "application/json",
            "User-Agent": "profile-stats-generator",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if "errors" in data:
        raise RuntimeError(f"GraphQL errors: {data['errors']}")
    return data["data"]["user"]


def compute_streaks(weeks):
    days = []
    for w in weeks:
        for d in w["contributionDays"]:
            days.append((d["date"], d["contributionCount"]))

    longest = 0
    run = 0
    for _, count in days:
        if count > 0:
            run += 1
            if run > longest:
                longest = run
        else:
            run = 0

    # Current streak: count backwards from today (allow today to be 0 if yesterday > 0)
    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    current = 0
    idx = len(days) - 1
    while idx >= 0 and days[idx][0] > today_str:
        idx -= 1
    if idx >= 0 and days[idx][0] == today_str and days[idx][1] == 0:
        idx -= 1
    while idx >= 0 and days[idx][1] > 0:
        current += 1
        idx -= 1

    weekly_totals = [sum(d["contributionCount"] for d in w["contributionDays"]) for w in weeks]
    return current, longest, weekly_totals


def aggregate_languages(user_data):
    seen_repos = set()
    lang_sizes = {}
    lang_colors = {}

    all_nodes = list(user_data["owned"]["nodes"]) + list(user_data["contributed"]["nodes"])
    for repo in all_nodes:
        if not repo:
            continue
        key = repo["nameWithOwner"]
        if key in seen_repos:
            continue
        seen_repos.add(key)
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            if name in EXCLUDE_LANGS:
                continue
            if name in ("C", "C++"):
                name = "C / C++"
            size = edge["size"]
            lang_sizes[name] = lang_sizes.get(name, 0) + size
            if name not in lang_colors:
                lang_colors[name] = LANG_COLORS.get(name) or edge["node"].get("color") or "#60A5FA"

    sorted_langs = sorted(lang_sizes.items(), key=lambda x: x[1], reverse=True)[:6]
    total = sum(size for _, size in sorted_langs) or 1
    result = []
    for name, size in sorted_langs:
        pct = (size / total) * 100.0
        result.append((name, pct, lang_colors[name]))
    return result, len(seen_repos)


def escape_xml(text):
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def build_activity_svg(total_contrib, total_commits, longest_streak, current_streak, repo_count, weekly_totals):
    w, h = 460, 200
    bar_area_x = 24
    bar_area_y = 142
    bar_area_w = w - 48
    bar_area_h = 38
    n = len(weekly_totals) or 1
    max_val = max(weekly_totals) if weekly_totals else 1
    if max_val == 0:
        max_val = 1

    slot_w = bar_area_w / n
    bar_w = max(2.5, min(5.5, slot_w - 2.2))

    bars = []
    for i, val in enumerate(weekly_totals):
        cx = bar_area_x + i * slot_w + (slot_w - bar_w) / 2
        if val > 0:
            bh = max(4.0, (val / max_val) * bar_area_h)
            by = bar_area_y + bar_area_h - bh
            bars.append(
                f'<rect x="{cx:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" rx="2" fill="url(#barGrad)" />'
            )
        else:
            by = bar_area_y + bar_area_h - 2
            bars.append(
                f'<rect x="{cx:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="2" rx="1" fill="#1E293B" />'
            )

    bars_svg = "\n    ".join(bars)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" fill="none">
  <defs>
    <linearGradient id="bgGrad" x1="0" y1="0" x2="{w}" y2="{h}" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#0D1117" />
      <stop offset="100%" stop-color="#111827" />
    </linearGradient>
    <linearGradient id="barGrad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#38BDF8" />
      <stop offset="100%" stop-color="#818CF8" />
    </linearGradient>
  </defs>

  <rect x="0.75" y="0.75" width="{w - 1.5}" height="{h - 1.5}" rx="12" fill="url(#bgGrad)" stroke="#21262D" stroke-width="1.5" />

  <text x="24" y="34" fill="#F0F6FC" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif" font-size="15" font-weight="600">GitHub activity</text>
  <text x="{w - 24}" y="34" text-anchor="end" fill="#8B949E" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="11">current streak {current_streak}d</text>

  <g font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif">
    <text x="24" y="76" fill="#F0F6FC" font-size="24" font-weight="700">{total_contrib}</text>
    <text x="24" y="94" fill="#8B949E" font-size="11">contributions</text>

    <text x="134" y="76" fill="#F0F6FC" font-size="24" font-weight="700">{total_commits}</text>
    <text x="134" y="94" fill="#8B949E" font-size="11">commits</text>

    <text x="244" y="76" fill="#F0F6FC" font-size="24" font-weight="700">{longest_streak}d</text>
    <text x="244" y="94" fill="#8B949E" font-size="11">longest streak</text>

    <text x="354" y="76" fill="#F0F6FC" font-size="24" font-weight="700">{repo_count}</text>
    <text x="354" y="94" fill="#8B949E" font-size="11">public repos</text>
  </g>

  <text x="24" y="130" fill="#8B949E" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="10.5">weekly contributions, last 12 months</text>

  <g>
    {bars_svg}
  </g>
</svg>
"""


def build_languages_svg(langs):
    w, h = 460, 200
    bar_x = 24
    bar_y = 56
    bar_w = w - 48
    bar_h = 10

    segments = []
    curr_x = float(bar_x)
    for i, (name, pct, color) in enumerate(langs):
        seg_w = (pct / 100.0) * bar_w
        if i == len(langs) - 1:
            seg_w = max(0.0, (bar_x + bar_w) - curr_x)
        segments.append(
            f'<rect x="{curr_x:.2f}" y="{bar_y}" width="{seg_w:.2f}" height="{bar_h}" fill="{color}" />'
        )
        curr_x += seg_w

    segments_svg = "\n    ".join(segments)

    items = []
    col_x = [24, 246]
    col_pct_x = [214, w - 24]
    row_y = [98, 132, 166]

    for idx, (name, pct, color) in enumerate(langs):
        col = idx % 2
        row = idx // 2
        if row >= len(row_y):
            break
        x = col_x[col]
        px = col_pct_x[col]
        y = row_y[row]
        items.append(
            f'<circle cx="{x + 5}" cy="{y - 4}" r="4.5" fill="{color}" />'
            f'<text x="{x + 17}" y="{y}" fill="#E6EDF3" font-family="-apple-system, BlinkMacSystemFont, \'Segoe UI\', Helvetica, Arial, sans-serif" font-size="12.5" font-weight="500">{escape_xml(name)}</text>'
            f'<text x="{px}" y="{y}" text-anchor="end" fill="#8B949E" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="11.5">{pct:.1f}%</text>'
        )

    items_svg = "\n    ".join(items)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" fill="none">
  <defs>
    <linearGradient id="bgGradLang" x1="0" y1="0" x2="{w}" y2="{h}" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#0D1117" />
      <stop offset="100%" stop-color="#111827" />
    </linearGradient>
    <clipPath id="barClip">
      <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="5" />
    </clipPath>
  </defs>

  <rect x="0.75" y="0.75" width="{w - 1.5}" height="{h - 1.5}" rx="12" fill="url(#bgGradLang)" stroke="#21262D" stroke-width="1.5" />

  <text x="24" y="34" fill="#F0F6FC" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif" font-size="15" font-weight="600">Languages</text>
  <text x="{w - 24}" y="34" text-anchor="end" fill="#8B949E" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="11">across my repositories</text>

  <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="5" fill="#1E293B" />
  <g clip-path="url(#barClip)">
    {segments_svg}
  </g>

  <g>
    {items_svg}
  </g>
</svg>
"""


def main():
    if not TOKEN:
        print("Error: GITHUB_TOKEN is required.", file=sys.stderr)
        sys.exit(1)

    os.makedirs(OUT_DIR, exist_ok=True)
    user = fetch_github_data()

    cal = user["contributionsCollection"]["contributionCalendar"]
    total_contrib = cal["totalContributions"]
    total_commits = user["contributionsCollection"]["totalCommitContributions"]
    current_streak, longest_streak, weekly_totals = compute_streaks(cal["weeks"])
    langs, repo_count = aggregate_languages(user)

    activity_svg = build_activity_svg(
        total_contrib=total_contrib,
        total_commits=total_commits,
        longest_streak=longest_streak,
        current_streak=current_streak,
        repo_count=repo_count,
        weekly_totals=weekly_totals,
    )
    languages_svg = build_languages_svg(langs)

    with open(os.path.join(OUT_DIR, "github-activity.svg"), "w", encoding="utf-8") as f:
        f.write(activity_svg)
    with open(os.path.join(OUT_DIR, "github-languages.svg"), "w", encoding="utf-8") as f:
        f.write(languages_svg)

    print(
        f"Generated stats for {USERNAME}: {total_contrib} contributions, {total_commits} commits, "
        f"{longest_streak}d longest streak, {current_streak}d current streak, {repo_count} repos, "
        f"top langs: {[(n, round(p, 1)) for n, p, _ in langs]}"
    )


if __name__ == "__main__":
    main()
