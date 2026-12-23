#!/usr/bin/env python3
"""Refresh the mechanical cells of every app table in readme.md.

An app table is any Markdown table with Project, ⭐ and Pushed columns. For every row,
fetch stars / last push / license via `gh api repos/<owner>/<repo>` and update the ⭐ and
Pushed cells and the license in the Project cell's <sub> line (`stack · license · ...`).
Tables with a Score column (the board) keep their row order; the others are sorted by ⭐.
Feature cells and scores are never touched. Requires the gh CLI. Use --dry-run to preview
changes.
"""

import argparse
import json
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

README = "readme.md"
LIVE_COLUMNS = {"Project", "⭐", "Pushed"}
FETCH_WORKERS = 8

REPO_RE = re.compile(r"github\.com/([\w.-]+/[\w.-]+)")
SUB_RE = re.compile(r"<sub>(.*?)</sub>")
SKIP_LICENSES = {"NOASSERTION", "OTHER"}


def split_row(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def join_row(cells):
    return "| " + " | ".join(cells) + " |"


def row_name(project_cell):
    return re.sub(r"\[([^]]+)\]\([^)]*\)", r"\1", project_cell.split("<br>")[0])


def format_stars(n):
    return f"{n / 1000:.1f}k".replace(".0k", "k") if n >= 1000 else str(n)


def parse_stars(cell):
    if not cell:
        return 0
    return float(cell[:-1]) * 1000 if cell.endswith("k") else float(cell)


def get_license(project_cell):
    m = SUB_RE.search(project_cell)
    parts = m.group(1).split(" · ") if m else []
    return parts[1] if len(parts) > 1 else None


def set_license(project_cell, value):
    m = SUB_RE.search(project_cell)
    parts = m.group(1).split(" · ")
    parts[1] = value
    return project_cell[:m.start(1)] + " · ".join(parts) + project_cell[m.end(1):]


def fetch_repo(repo):
    proc = subprocess.run(["gh", "api", f"repos/{repo}"], capture_output=True, text=True)
    if proc.returncode != 0:
        detail = proc.stderr.strip().splitlines()[-1] if proc.stderr.strip() else "unknown error"
        print(f"  ! {repo}: gh api failed: {detail}", file=sys.stderr)
        return None
    data = json.loads(proc.stdout)
    return {
        "stars": data.get("stargazers_count"),
        # YYYY‑MM with a non-breaking hyphen (U+2011) so the narrow cell never wraps
        "pushed": (data.get("pushed_at") or "")[:7].replace("-", "\u2011"),
        "license": (data.get("license") or {}).get("spdx_id"),
    }


def row_repo(project_cell):
    match = REPO_RE.search(project_cell)
    return match.group(1).removesuffix(".git") if match else None


def find_tables(lines):
    """Yield (header cells, index of the first row, index after the last row)."""
    i = 0
    while i < len(lines):
        header = split_row(lines[i]) if lines[i].startswith("|") else []
        if not LIVE_COLUMNS <= set(header):
            i += 1
            continue
        start = end = i + 2  # skip the header and the |---| line
        while end < len(lines) and lines[end].startswith("|"):
            end += 1
        yield header, start, end
        i = end


def refresh_row(row, data):
    """Update the row's cells (a dict by column name). Return True if anything changed."""
    name = row_name(row["Project"])
    changes = []

    def update(label, old, new):
        if new and new != old:
            changes.append(f"{label} {old or '—'} → {new}")
            return True
        return False

    stars = format_stars(data["stars"]) if data["stars"] is not None else None
    if update("⭐", row["⭐"], stars):
        row["⭐"] = stars
    if update("Pushed", row["Pushed"], data["pushed"]):
        row["Pushed"] = data["pushed"]
    license_ = data["license"] if data["license"] not in SKIP_LICENSES else None
    old_license = get_license(row["Project"])
    if license_ and old_license is None:
        print(f"  ! {name}: no `<sub>stack · license</sub>` line, license skipped", file=sys.stderr)
    elif update("License", old_license, license_):
        row["Project"] = set_license(row["Project"], license_)
    if changes:
        print(f"  {name}: {'; '.join(changes)}")
    return bool(changes)


def main():
    ap = argparse.ArgumentParser(description="Refresh stars, last push, and license cells in readme.md's app tables.")
    ap.add_argument("--dry-run", action="store_true", help="print changes without writing readme.md")
    ap.add_argument("--strict", action="store_true", help="exit non-zero if any repo fetch fails")
    args = ap.parse_args()

    with open(README, encoding="utf-8") as fh:
        text = fh.read()
    lines = text.splitlines()

    tables = []
    for header, start, end in find_tables(lines):
        rows = []
        for line in lines[start:end]:
            cells = split_row(line)
            if len(cells) != len(header):
                sys.exit(f"unexpected row width ({len(cells)} cells, header has {len(header)}): {cells[:3]}")
            rows.append(dict(zip(header, cells)))
        tables.append((header, start, end, rows))
    if not tables:
        sys.exit(f"no table with {', '.join(sorted(LIVE_COLUMNS))} columns found in {README}")

    repos = {row_repo(row["Project"]) for *_, rows in tables for row in rows} - {None}
    with ThreadPoolExecutor(FETCH_WORKERS) as pool:
        fetched = dict(zip(repos, pool.map(fetch_repo, repos)))

    changed = failures = 0
    for header, start, end, rows in tables:
        stars = {}
        for row in rows:
            repo = row_repo(row["Project"])
            data = fetched.get(repo)
            if repo is None:
                print(f"  ! {row_name(row['Project'])}: no GitHub repo link, skipped")
            elif data is None:
                failures += 1
            else:
                changed += refresh_row(row, data)
            exact = data["stars"] if data else None
            stars[id(row)] = exact if exact is not None else parse_stars(row["⭐"])
        if "Score" not in header:
            rows.sort(key=lambda row: -stars[id(row)])
        # Row counts don't change, so later tables' indices stay valid
        lines[start:end] = [join_row(row.values()) for row in rows]

    if args.dry_run:
        print(f"dry run: {changed} row(s) would change, {failures} fetch failure(s)")
    else:
        new_text = "\n".join(lines) + ("\n" if text.endswith("\n") else "")
        if new_text != text:
            with open(README, "w", encoding="utf-8") as fh:
                fh.write(new_text)
        print(f"done: {changed} row(s) updated, {failures} fetch failure(s)")
    if failures and args.strict:
        sys.exit(f"{failures} repo fetch(es) failed")


if __name__ == "__main__":
    main()
