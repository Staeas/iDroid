# SPDX-License-Identifier: GPL-3.0-or-later
"""Keep an upstream merge conflict visible even when repository Issues are disabled."""

import argparse
import json
import os
from pathlib import Path
import subprocess


def gh(*args):
    return subprocess.check_output(["gh", *args], text=True).strip()


def report(repo, tag, commit, conflicts_file):
    conflicts = conflicts_file.read_text(encoding="utf-8").strip()
    if not conflicts:
        raise ValueError("The merge failed without conflicted files; this is not a sync conflict.")
    title = f"Upstream sync conflict: {tag}"
    body = (
        f"Automatic merge of official iDroid `{tag}` (`{commit}`) onto `main` "
        "hit conflicts. Main was left untouched; no APK was built or released.\n\n"
        f"Conflicting files:\n```\n{conflicts}\n```\n\n"
        "Resolve these conflicts while preserving Mate customizations, update the "
        "runtime pin, then build and test the resulting sync PR before merging.\n"
    )
    if os.environ.get("MATE_SYNC_BACKUP_REF"):
        body += ("\nComplete pre-update source backup: `" + os.environ["MATE_SYNC_BACKUP_REF"]
                 + "`. Kernel/GPU updates already use the official versions in this merge "
                 "attempt; the list above contains the remaining conflicts.\n")
    body_file = conflicts_file.with_suffix(".md")
    body_file.write_text(body, encoding="utf-8")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as output:
            output.write("## Upstream sync needs conflict resolution\n\n" + body + "\n")

    if not json.loads(gh("api", f"repos/{repo}"))["has_issues"]:
        print("::warning::Repository Issues are disabled. The conflict report is retained "
              "in the job summary and Upstream-Sync-Conflict artifact; main is unchanged.")
        return

    issues = json.loads(gh(
        "issue", "list", "--repo", repo, "--state", "open", "--search",
        f'"{title}" in:title', "--json", "number,title,url",
    ))
    existing = next((issue for issue in issues if issue["title"] == title), None)
    if existing:
        print(gh("issue", "edit", str(existing["number"]), "--repo", repo,
                 "--body-file", str(body_file)))
    else:
        print(gh("issue", "create", "--repo", repo, "--title", title,
                 "--body-file", str(body_file)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--conflicts-file", required=True, type=Path)
    args = parser.parse_args()
    report(os.environ["GH_REPO"], args.tag, args.commit, args.conflicts_file)


if __name__ == "__main__":
    main()
