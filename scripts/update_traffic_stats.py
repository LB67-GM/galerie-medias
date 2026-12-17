#!/usr/bin/env python3
"""Fetch GitHub traffic (clones, views) and release downloads into stats/."""

import csv
import json
import os
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATS_DIR = ROOT / "stats"
CSV_PATH = STATS_DIR / "traffic_history.csv"
MD_PATH = STATS_DIR / "TRAFFIC.md"

FIELDNAMES = ["date", "clones", "unique_cloners", "views", "unique_visitors"]


def github_get(url: str, token: str):
    """Perform an authenticated GitHub REST API GET request."""
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "galerie-medias-traffic-tracker",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def load_existing() -> dict[str, dict[str, int]]:
    """Load existing daily rows keyed by YYYY-MM-DD."""
    rows: dict[str, dict[str, int]] = {}
    if not CSV_PATH.exists():
        return rows
    with CSV_PATH.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            d = row["date"].strip()
            rows[d] = {
                "clones": int(row.get("clones", 0) or 0),
                "unique_cloners": int(row.get("unique_cloners", 0) or 0),
                "views": int(row.get("views", 0) or 0),
                "unique_visitors": int(row.get("unique_visitors", 0) or 0),
            }
    return rows


def main() -> None:
    repo = os.environ.get("GITHUB_REPOSITORY", "LB67-GM/galerie-medias")
    token = os.environ.get("TRAFFIC_TOKEN", "").strip()
    if not token:
        raise SystemExit(
            "TRAFFIC_TOKEN secret is missing. Create a GitHub PAT (repo scope or "
            "Administration: Read) and add it under Settings -> Secrets -> Actions as TRAFFIC_TOKEN."
        )

    base = f"https://api.github.com/repos/{repo}"
    clones_data = github_get(f"{base}/traffic/clones?per=day", token)
    views_data = github_get(f"{base}/traffic/views?per=day", token)
    releases_data = github_get(f"{base}/releases", token)

    rows = load_existing()

    for entry in clones_data.get("clones", []):
        d = entry["timestamp"][:10]
        cur = rows.setdefault(d, {"clones": 0, "unique_cloners": 0, "views": 0, "unique_visitors": 0})
        cur["clones"] = max(cur["clones"], int(entry.get("count", 0)))
        cur["unique_cloners"] = max(cur["unique_cloners"], int(entry.get("uniques", 0)))

    for entry in views_data.get("views", []):
        d = entry["timestamp"][:10]
        cur = rows.setdefault(d, {"clones": 0, "unique_cloners": 0, "views": 0, "unique_visitors": 0})
        cur["views"] = max(cur["views"], int(entry.get("count", 0)))
        cur["unique_visitors"] = max(cur["unique_visitors"], int(entry.get("uniques", 0)))

    STATS_DIR.mkdir(parents=True, exist_ok=True)
    sorted_dates = sorted(rows.keys())
    with CSV_PATH.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        writer.writeheader()
        for d in sorted_dates:
            writer.writerow({"date": d, **rows[d]})

    tot_clones = sum(r["clones"] for r in rows.values())
    tot_unique_cloners = sum(r["unique_cloners"] for r in rows.values())
    tot_views = sum(r["views"] for r in rows.values())
    tot_unique_visitors = sum(r["unique_visitors"] for r in rows.values())

    release_lines = []
    tot_release_dl = 0
    for rel in releases_data:
        tag = rel.get("tag_name", "")
        for asset in rel.get("assets", []):
            cnt = int(asset.get("download_count", 0))
            tot_release_dl += cnt
            release_lines.append(f"- `{tag}` / `{asset.get('name')}`: **{cnt}**")

    md = [
        f"# Traffic & Clones History — `{repo}`",
        "",
        "## Cumulative Summary (archived daily)",
        f"- **Tracked days:** {len(sorted_dates)}",
        f"- **Total Git clones:** {tot_clones}",
        f"- **Sum of daily unique cloners:** {tot_unique_cloners}",
        f"- **Total page views:** {tot_views}",
        f"- **Sum of daily unique visitors:** {tot_unique_visitors}",
        f"- **Total Release asset downloads:** {tot_release_dl}",
        "",
        "## Release Downloads",
        *(release_lines or ["- No release assets found."]),
        "",
        "## Recent Daily Traffic (last 14 recorded days)",
        "| Date | Clones | Unique Cloners | Views | Unique Visitors |",
        "|---|---:|---:|---:|---:|",
    ]
    for d in sorted_dates[-14:][::-1]:
        r = rows[d]
        md.append(
            f"| {d} | {r['clones']} | {r['unique_cloners']} | {r['views']} | {r['unique_visitors']} |"
        )
    md.append("")
    MD_PATH.write_text("\n".join(md), encoding="utf-8")
    print(f"Updated {CSV_PATH} ({len(sorted_dates)} days) and {MD_PATH}")


if __name__ == "__main__":
    main()
