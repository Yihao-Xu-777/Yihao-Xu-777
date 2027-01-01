"""Refresh verified merged contributions using the GitHub REST API."""
import html
import json
import os
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
USER = "Yihao-Xu-777"
PROJECTS = ("stablyai/orca", "Valen-Team/Valen-Skydive")
START = "<!-- CONTRIBUTIONS:START -->"
END = "<!-- CONTRIBUTIONS:END -->"


def api(path):
    request = Request("https://api.github.com/" + path, headers={
        "Authorization": "Bearer " + os.environ["GH_TOKEN"],
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "profile-contributions",
    })
    with urlopen(request, timeout=30) as response:
        return json.load(response)


def collect():
    projects = []
    for repo in PROJECTS:
        metadata = api("repos/" + repo)
        query = urlencode({"q": f"repo:{repo} author:{USER} is:pr is:merged",
                           "sort": "updated", "order": "desc", "per_page": 100})
        result = api("search/issues?" + query)
        if result.get("incomplete_results"):
            raise RuntimeError("GitHub returned incomplete search results")
        if result["total_count"] > 1000:
            raise RuntimeError("Contribution history exceeds GitHub search limit")
        items = list(result["items"])
        for page in range(2, (result["total_count"] + 99) // 100 + 1):
            batch = api("search/issues?" + query + "&page=" + str(page))
            if batch.get("incomplete_results"):
                raise RuntimeError("GitHub returned incomplete search results")
            items.extend(batch["items"])
        # Search provides total counts. Fetch matching PRs to obtain actual merge dates.
        merged = [api("repos/" + repo + "/pulls/" + str(item["number"]))
                  for item in items]
        dates = [item["merged_at"] for item in merged if item["merged_at"]]
        if not dates:
            continue
        projects.append((metadata, result["total_count"], max(dates)))
    return sorted(projects, key=lambda project: project[0]["stargazers_count"], reverse=True)


def render(projects):
    rows = ["<table>", '<thead><tr><th width="460">Project</th><th>Stars</th><th>Merged PRs</th><th>Latest</th></tr></thead>', "<tbody>"]
    for repo, count, date in projects:
        name = html.escape(repo["full_name"])
        stars = repo["stargazers_count"]
        label = f"{stars / 1000:.1f}k" if stars >= 1000 else str(stars)
        link = repo["html_url"] + "/pulls?" + urlencode({"q": f"is:pr is:merged author:{USER}"})
        month = datetime.fromisoformat(date.replace("Z", "+00:00")).strftime("%b %Y").replace(" ", "&nbsp;")
        rows.append(f'<tr><td><img src="{html.escape(repo["owner"]["avatar_url"], quote=True)}&amp;s=40" width="16" height="16" alt=""> <a href="{repo["html_url"]}">{name}</a></td><td align="right">{label}</td><td align="center"><a href="{html.escape(link, quote=True)}">{count} PRs ↗</a></td><td>{month}</td></tr>')
    return "\n".join(rows + ["</tbody>", "</table>"])


def main():
    readme = ROOT / "README.md"
    content = readme.read_text(encoding="utf-8")
    if content.count(START) != 1 or content.count(END) != 1:
        raise RuntimeError("README must contain exactly one contribution block")
    before, remaining = content.split(START)
    _, after = remaining.split(END)
    table = render(collect())
    readme.write_text(before + START + "\n\n" + table + "\n\n" + END + after, encoding="utf-8")


if __name__ == "__main__":
    main()
