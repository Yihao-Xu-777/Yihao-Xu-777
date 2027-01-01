"""Auto-discover and refresh merged & in-review upstream contributions + monochrome telemetry SVGs."""
from __future__ import annotations

import html
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
USER = "Yihao-Xu-777"
EXCLUDE_OWNERS = frozenset({USER.lower()})
# Optional: exclude specific low-star internal/private-like repos from the public tables.
EXCLUDE_REPOS = frozenset({"arcueidmp/vincair-multi-agent-wm"})
MIN_STARS_MAIN = 500

START = "<!-- CONTRIBUTIONS:START -->"
END = "<!-- CONTRIBUTIONS:END -->"


def api(path: str) -> dict:
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not token:
        raise RuntimeError("GH_TOKEN or GITHUB_TOKEN must be set")
    request = Request(
        "https://api.github.com/" + path,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "profile-contributions",
        },
    )
    with urlopen(request, timeout=30) as response:
        return json.load(response)


def search_prs(qualifier: str) -> list[dict]:
    excl = " ".join(f"-user:{owner}" for owner in sorted(EXCLUDE_OWNERS))
    query = urlencode({
        "q": f"author:{USER} is:pr {qualifier} {excl}".strip(),
        "sort": "updated",
        "order": "desc",
        "per_page": 100,
    })
    items: list[dict] = []
    page = 1
    while True:
        result = api(f"search/issues?{query}&page={page}")
        if result.get("incomplete_results"):
            raise RuntimeError("GitHub returned incomplete search results")
        batch = result.get("items", [])
        items.extend(batch)
        if page * 100 >= result["total_count"] or not batch or page >= 10:
            break
        page += 1
    return items


def fmt_stars(stars: int) -> str:
    if stars < 1000:
        return str(stars)
    return f"{stars / 1000:.1f}k"


def fmt_month(iso_date: str) -> str:
    return datetime.fromisoformat(iso_date.replace("Z", "+00:00")).strftime("%b %Y").replace(" ", "&nbsp;")


def group_by_repo(items: list[dict], *, merged: bool) -> list[tuple[dict, int, str]]:
    grouped: dict[str, dict] = {}
    for item in items:
        repo_path = item["repository_url"].removeprefix("https://api.github.com/repos/")
        if repo_path.lower() in EXCLUDE_REPOS:
            continue
        stamp = item.get("pull_request", {}).get("merged_at") if merged else item.get("created_at")
        if not stamp:
            continue
        entry = grouped.setdefault(repo_path, {"count": 0, "latest": ""})
        entry["count"] += 1
        if stamp > entry["latest"]:
            entry["latest"] = stamp

    # Deduplicate after following GitHub repo rename redirects (e.g. open-skydive -> Valen-Skydive)
    dedup: dict[str, tuple[dict, int, str]] = {}
    for repo_path, info in grouped.items():
        meta = api(f"repos/{repo_path}")
        if meta.get("private"):
            continue
        key = meta["full_name"].lower()
        if key in EXCLUDE_REPOS:
            continue
        if key in dedup:
            prev_meta, prev_count, prev_latest = dedup[key]
            dedup[key] = (prev_meta, prev_count + info["count"], max(prev_latest, info["latest"]))
        else:
            dedup[key] = (meta, info["count"], info["latest"])

    return sorted(dedup.values(), key=lambda p: (-p[0]["stargazers_count"], -p[1], p[0]["full_name"].lower()))


def render_table(projects: list[tuple[dict, int, str]], *, merged: bool) -> str:
    pr_header = "Merged PRs" if merged else "Open PRs"
    date_header = "Latest" if merged else "Opened"
    state_q = "is:merged" if merged else "is:open"
    rows = [
        "<table>",
        f'<thead><tr><th width="460">Project</th><th width="90">Stars</th><th width="130">{pr_header}</th><th width="100">{date_header}</th></tr></thead>',
        "<tbody>",
    ]
    for repo, count, date in projects:
        name = html.escape(repo["full_name"])
        stars = fmt_stars(repo["stargazers_count"])
        link = repo["html_url"] + "/pulls?" + urlencode({"q": f"is:pr {state_q} author:{USER}"})
        noun = "PR" if count == 1 else "PRs"
        month = fmt_month(date)
        avatar = html.escape(repo["owner"]["avatar_url"], quote=True)
        sep = "&amp;" if "?" in avatar else "?"
        rows.append(
            f'<tr><td><img src="{avatar}{sep}s=40" width="16" height="16" alt=""> '
            f'<a href="{html.escape(repo["html_url"], quote=True)}">{name}</a></td>'
            f'<td align="right">{stars}</td>'
            f'<td align="center"><a href="{html.escape(link, quote=True)}">{count} {noun} ↗</a></td>'
            f"<td>{month}</td></tr>"
        )
    return "\n".join(rows + ["</tbody>", "</table>"])


def render_stats_svg(*, dark: bool, merged_prs: int, open_prs: int, total_stars: int, repo_count: int) -> str:
    bg = "#000000" if dark else "#ffffff"
    border = "#262626" if dark else "#e5e5e5"
    fg = "#ffffff" if dark else "#111111"
    muted = "#8a8a8a" if dark else "#666666"
    cross = "#525252" if dark else "#a3a3a3"
    sheen = "#ffffff" if dark else "#000000"
    sheen_op = "0.09" if dark else "0.05"
    updated = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 96" role="img" aria-label="Open Source Telemetry">
  <defs>
    <linearGradient id="sheen" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0" stop-color="{sheen}" stop-opacity="0"/>
      <stop offset="0.5" stop-color="{sheen}" stop-opacity="1"/>
      <stop offset="1" stop-color="{sheen}" stop-opacity="0"/>
    </linearGradient>
    <clipPath id="frame"><rect x="0.5" y="0.5" width="1079" height="95" rx="8"/></clipPath>
  </defs>
  <style>
    .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }}
    .sans {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; }}
    .sweep {{ animation: sweep 5.5s linear infinite; }}
    @keyframes sweep {{ from {{ transform: translateX(-220px); }} to {{ transform: translateX(1260px); }} }}
    @media (prefers-reduced-motion: reduce) {{ .sweep {{ animation: none; opacity: 0; }} }}
  </style>
  <g clip-path="url(#frame)">
    <rect width="1080" height="96" fill="{bg}"/>
    <rect class="sweep" x="0" y="0" width="220" height="96" fill="url(#sheen)" opacity="{sheen_op}"/>
  </g>
  <rect x="0.5" y="0.5" width="1079" height="95" rx="8" fill="none" stroke="{border}"/>
  <!-- Crosshairs matching dark.svg / light.svg -->
  <path d="M18 18h8m-4 -4v8 M1054 18h8m-4 -4v8 M18 78h8m-4 -4v8 M1054 78h8m-4 -4v8" stroke="{cross}" stroke-width="1"/>
  <!-- 4 Monochrome Telemetry Columns -->
  <line x1="270" y1="22" x2="270" y2="74" stroke="{border}"/>
  <line x1="540" y1="22" x2="540" y2="74" stroke="{border}"/>
  <line x1="810" y1="22" x2="810" y2="74" stroke="{border}"/>

  <text x="56" y="38" class="mono" font-size="11" fill="{muted}" letter-spacing="1.2">MERGED PRS</text>
  <text x="56" y="68" class="sans" font-size="24" font-weight="600" fill="{fg}">{merged_prs}</text>

  <text x="310" y="38" class="mono" font-size="11" fill="{muted}" letter-spacing="1.2">IN REVIEW</text>
  <text x="310" y="68" class="sans" font-size="24" font-weight="600" fill="{fg}">{open_prs}</text>

  <text x="580" y="38" class="mono" font-size="11" fill="{muted}" letter-spacing="1.2">UPSTREAM STARS</text>
  <text x="580" y="68" class="sans" font-size="24" font-weight="600" fill="{fg}">{fmt_stars(total_stars)}+</text>

  <text x="850" y="38" class="mono" font-size="11" fill="{muted}" letter-spacing="1.2">ECOSYSTEMS · {updated}</text>
  <text x="850" y="68" class="sans" font-size="24" font-weight="600" fill="{fg}">{repo_count} repos</text>
</svg>
"""


def main() -> None:
    merged_projects = group_by_repo(search_prs("is:merged"), merged=True)
    open_projects = group_by_repo(search_prs("is:open"), merged=False)

    if not merged_projects:
        raise RuntimeError("No merged external PRs found; refusing to overwrite README.md")

    # Exclude repos from the "In Review" fold if they already appear in the main merged table
    merged_names = {p[0]["full_name"].lower() for p in merged_projects}
    open_only_projects = [p for p in open_projects if p[0]["full_name"].lower() not in merged_names]

    main_merged = [p for p in merged_projects if p[0]["stargazers_count"] >= MIN_STARS_MAIN] or merged_projects
    folded_merged = [p for p in merged_projects if p not in main_merged]

    sections = [render_table(main_merged, merged=True)]
    if folded_merged:
        noun = "project" if len(folded_merged) == 1 else "projects"
        sections.append(
            f"<details>\n<summary>{len(folded_merged)} more merged {noun} (under {MIN_STARS_MAIN} stars)</summary>\n\n"
            + render_table(folded_merged, merged=True)
            + "\n\n</details>"
        )
    if open_only_projects:
        total_open_only = sum(p[1] for p in open_only_projects)
        pr_noun = "PR" if total_open_only == 1 else "PRs"
        sections.append(
            f"<details>\n<summary>In Review &nbsp;·&nbsp; {total_open_only} open {pr_noun} across active AI agent projects</summary>\n\n"
            + render_table(open_only_projects, merged=False)
            + "\n\n</details>"
        )

    readme = ROOT / "README.md"
    content = readme.read_text(encoding="utf-8")
    if content.count(START) != 1 or content.count(END) != 1:
        raise RuntimeError("README.md must contain exactly one CONTRIBUTIONS block")
    before, remaining = content.split(START)
    _, after = remaining.split(END)
    readme.write_text(before + START + "\n\n" + "\n\n".join(sections) + "\n\n" + END + after, encoding="utf-8", newline="\n")

    # Compute summary telemetry for monochrome SVG strip
    all_unique = {p[0]["full_name"].lower(): p[0]["stargazers_count"] for p in merged_projects + open_projects}
    merged_pr_total = sum(p[1] for p in merged_projects)
    open_pr_total = sum(p[1] for p in open_projects)
    total_stars = sum(all_unique.values())

    for is_dark, fname in ((True, "stats-dark.svg"), (False, "stats-light.svg")):
        (ROOT / fname).write_text(
            render_stats_svg(
                dark=is_dark,
                merged_prs=merged_pr_total,
                open_prs=open_pr_total,
                total_stars=total_stars,
                repo_count=len(all_unique),
            ),
            encoding="utf-8",
            newline="\n",
        )


if __name__ == "__main__":
    main()
