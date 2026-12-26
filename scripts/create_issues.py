"""Create the starter labels and issues on GitHub in one run.

Reads scripts/starter_issues.json and uses the GitHub REST API through the
`gh` command line tool, so `gh` must be signed in with access to the repo.

    python scripts/create_issues.py --repo Feescope-xyz/feescope --dry-run
    python scripts/create_issues.py --repo Feescope-xyz/feescope

Labels that already exist are updated. Issues whose title already exists
(open or closed) are skipped, so running it twice is safe.
"""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

SPEC = Path(__file__).with_name("starter_issues.json")


def issue_body(issue: dict) -> str:
    criteria = "\n".join(f"- [ ] {c}" for c in issue["criteria"])
    return (
        f"## Summary\n\n{issue['summary']}\n\n"
        f"## Acceptance criteria\n\n{criteria}\n\n"
        f"## Tech stack\n\n{issue['stack']}\n\n"
        "## Before you start\n\n"
        "Comment here or apply through Drips and wait to be assigned. "
        "See CONTRIBUTING.md for how we work.\n"
    )


def gh_api(*args: str, data: dict | None = None) -> object:
    cmd = ["gh", "api", *args]
    result = subprocess.run(
        cmd,
        input=json.dumps(data) if data is not None else None,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd)} failed: {result.stderr.strip()}")
    return json.loads(result.stdout) if result.stdout.strip() else None


def existing_titles(repo: str) -> set[str]:
    titles: set[str] = set()
    page = 1
    while True:
        batch = gh_api(f"repos/{repo}/issues?state=all&per_page=100&page={page}")
        titles |= {i["title"] for i in batch if "pull_request" not in i}
        if len(batch) < 100:
            return titles
        page += 1


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", required=True, help="owner/name")
    parser.add_argument("--dry-run", action="store_true", help="Print what would be created")
    args = parser.parse_args()
    spec = json.loads(SPEC.read_text())

    if args.dry_run:
        for label in spec["labels"]:
            print(f"label: {label['name']}")
        for issue in spec["issues"]:
            print(f"\nissue: {issue['title']}\nlabels: {', '.join(issue['labels'])}\n")
            print(issue_body(issue))
        return

    current = {lab["name"] for lab in gh_api(f"repos/{args.repo}/labels?per_page=100")}
    for label in spec["labels"]:
        if label["name"] in current:
            name = label["name"].replace(" ", "%20").replace(":", "%3A")
            gh_api("-X", "PATCH", f"repos/{args.repo}/labels/{name}", "--input", "-", data=label)
        else:
            gh_api("-X", "POST", f"repos/{args.repo}/labels", "--input", "-", data=label)
        print(f"label ready: {label['name']}")

    titles = existing_titles(args.repo)
    for issue in spec["issues"]:
        if issue["title"] in titles:
            print(f"skipped (exists): {issue['title']}")
            continue
        created = gh_api(
            "-X",
            "POST",
            f"repos/{args.repo}/issues",
            "--input",
            "-",
            data={"title": issue["title"], "body": issue_body(issue), "labels": issue["labels"]},
        )
        print(f"created #{created['number']}: {issue['title']}")


if __name__ == "__main__":
    main()
