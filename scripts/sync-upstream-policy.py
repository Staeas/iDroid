# SPDX-License-Identifier: GPL-3.0-or-later
"""Back up Mate sources and prefer official performance components during a sync."""

import argparse
import os
from pathlib import Path
import subprocess


# Keep the performance implementation and its coupled test entry points together.
# Camera, firmware preparation, Android identity and signing are not overridden here.
OFFICIAL_PERFORMANCE_PATHS = (
    "kernel", "gpu", "scripts/test-host.sh", "tests/guest/metalsurf.m",
)


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args], text=True).strip()


def backup(tag, repo):
    base = git(repo, "rev-parse", "HEAD")
    name = f"mate-backup/{tag}/{base}"
    ref = f"refs/tags/{name}"
    git(repo, "check-ref-format", ref)
    existing = subprocess.run(
        ["git", "-C", str(repo), "show-ref", "--verify", "--quiet", ref],
        check=False,
    )
    if existing.returncode == 1:
        git(repo, "tag", name, base)
    elif existing.returncode != 0:
        raise RuntimeError("Could not check the source backup tag.")
    if git(repo, "rev-parse", ref + "^{commit}") != base:
        raise RuntimeError("The source backup tag does not match current main.")
    # Never force an existing backup tag. A failed backup prevents the merge.
    git(repo, "push", "origin", ref)
    return name


def prefer_performance(upstream, backup_ref, repo):
    base = git(repo, "rev-parse", "HEAD")
    if git(repo, "rev-parse", "refs/tags/" + backup_ref + "^{commit}") != base:
        raise RuntimeError("A source backup of current main is required before applying updates.")
    if git(repo, "rev-parse", "MERGE_HEAD") != git(repo, "rev-parse", upstream + "^{commit}"):
        raise RuntimeError("Performance updates require the expected pending upstream merge.")
    # Restore entire source trees, including removal of obsolete Mate-only patch files.
    # Picking only a patch series file would leave stale, unlisted patches behind.
    git(repo, "restore", "--source", upstream, "--staged", "--worktree", "--",
        *OFFICIAL_PERFORMANCE_PATHS)
    body = (
        "## Upstream performance update policy\n\n"
        f"Complete pre-update source backup: `{backup_ref}` (`{base}`).\n\n"
        f"Official source: `{upstream}`. Replaced with the official versions:\n\n"
        + "".join(f"- `{path}`\n" for path in OFFICIAL_PERFORMANCE_PATHS)
        + "\nOther customizations use normal merge rules. Remaining conflicts stop the sync.\n"
    )
    report = repo / "build/upstream-sync-policy.md"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(body, encoding="utf-8")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
            summary.write(body + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    save = commands.add_parser("backup")
    save.add_argument("--tag", required=True)
    apply = commands.add_parser("apply")
    apply.add_argument("--upstream", required=True)
    apply.add_argument("--backup", required=True)
    args = parser.parse_args()
    repo = Path.cwd()
    if args.command == "backup":
        print(backup(args.tag, repo))
    else:
        prefer_performance(args.upstream, args.backup, repo)


if __name__ == "__main__":
    main()
