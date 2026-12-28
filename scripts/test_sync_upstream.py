# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise conflict notifications and resumption of existing upstream sync PRs."""

import importlib.util
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import textwrap
import unittest
from unittest import mock


SCRIPTS = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("report_sync_conflict", SCRIPTS / "report-sync-conflict.py")
reporter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reporter)
policy_spec = importlib.util.spec_from_file_location("sync_upstream_policy", SCRIPTS / "sync-upstream-policy.py")
policy = importlib.util.module_from_spec(policy_spec)
policy_spec.loader.exec_module(policy)


class ConflictReportTest(unittest.TestCase):
    def setUp(self):
        output = contextlib.redirect_stdout(io.StringIO())
        output.__enter__()
        self.addCleanup(output.__exit__, None, None, None)
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.paths = self.root / "conflicts.txt"
        self.paths.write_text("guest/camera/provider.m\nkernel/iokit.cpp\n", encoding="utf-8")
        self.summary = self.root / "summary.md"
        env = mock.patch.dict(os.environ, GITHUB_STEP_SUMMARY=str(self.summary))
        env.start()
        self.addCleanup(env.stop)
        cli_patch = mock.patch.object(reporter, "gh")
        self.cli = cli_patch.start()
        self.addCleanup(cli_patch.stop)

    def report(self):
        reporter.report("owner/repo", "v0.13.0", "a" * 40, self.paths)

    def test_disabled_issues_keep_report_without_calling_issue_api(self):
        self.cli.return_value = json.dumps({"has_issues": False})
        self.report()
        self.cli.assert_called_once_with("api", "repos/owner/repo")
        self.assertIn("guest/camera/provider.m", self.summary.read_text())
        self.assertIn("Main was left untouched", self.paths.with_suffix(".md").read_text())

    def test_enabled_issues_create_report_using_body_file(self):
        self.cli.side_effect = [json.dumps({"has_issues": True}), "[]", "https://example.invalid/issue/1"]
        self.report()
        self.assertEqual(self.cli.call_args.args, (
            "issue", "create", "--repo", "owner/repo", "--title",
            "Upstream sync conflict: v0.13.0", "--body-file", str(self.paths.with_suffix(".md")),
        ))
        self.assertIn("kernel/iokit.cpp", self.paths.with_suffix(".md").read_text())

    def test_exact_existing_issue_is_reused(self):
        self.cli.side_effect = [json.dumps({"has_issues": True}), json.dumps([
            {"number": 1, "title": "Upstream sync conflict: v0.13.0-rc", "url": "wrong"},
            {"number": 2, "title": "Upstream sync conflict: v0.13.0", "url": "expected"},
        ]), "expected"]
        self.report()
        self.assertEqual(self.cli.call_count, 3)
        self.assertEqual(self.cli.call_args.args[:5], ("issue", "edit", "2", "--repo", "owner/repo"))

    def test_api_failure_is_visible_and_report_survives(self):
        self.cli.side_effect = subprocess.CalledProcessError(1, ["gh", "api"])
        with self.assertRaises(subprocess.CalledProcessError):
            self.report()
        self.assertTrue(self.summary.exists())
        self.assertTrue(self.paths.with_suffix(".md").exists())

    def test_non_conflict_merge_failure_is_not_reported_as_conflict(self):
        self.paths.write_text("", encoding="utf-8")
        with self.assertRaises(ValueError):
            self.report()
        self.cli.assert_not_called()


class SyncPrRecoveryTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.env = dict(os.environ, GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_NOSYSTEM="1")
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Sync Test")
        self.git("config", "user.email", "sync-test@example.invalid")
        self.commit("base.txt", "base")
        self.git("checkout", "-q", "-b", "official")
        self.commit("official.txt", "official")
        self.upstream = self.git("rev-parse", "HEAD")
        self.git("checkout", "-q", "main")
        self.commit("mate.txt", "mate")
        self.git("checkout", "-q", "-b", "sync/v0.13.0")
        self.git("merge", "--no-ff", "official", "-m", "sync")
        self.head = self.git("rev-parse", "HEAD")
        self.git("checkout", "-q", "main")
        remote = self.root / "remote.git"
        self.git("clone", "--bare", ".", str(remote))
        self.git("remote", "add", "origin", str(remote))
        tools = self.root / "bin"
        tools.mkdir()
        cli = tools / "gh"
        cli.write_text(
            '#!/bin/sh\n# SPDX-License-Identifier: GPL-3.0-or-later\n'
            'printf "%s\\n" "$*" >> "$GH_CALLS"\n'
            'printf "%s\\n" "$TEST_PR"\n', encoding="utf-8",
        )
        cli.chmod(0o755)
        self.calls = self.root / "gh-calls"
        self.output = self.root / "outputs"
        self.env.update(PATH=str(tools) + os.pathsep + os.environ["PATH"],
                        GH_CALLS=str(self.calls), TEST_PR="12", GITHUB_OUTPUT=str(self.output))

    def git(self, *args):
        return subprocess.check_output(
            ["git", *args], cwd=self.repo, env=self.env, text=True, stderr=subprocess.PIPE,
        ).strip()

    def commit(self, path, text):
        (self.repo / path).write_text(text, encoding="utf-8")
        self.git("add", path)
        self.git("-c", "commit.gpgsign=false", "commit", "-q", "-m", text)

    def recover(self):
        source = (SCRIPTS.parent / ".github/workflows/sync-upstream.yml").read_text()
        source = source.split("# BEGIN existing sync PR recovery", 1)[1].split("\n", 1)[1]
        source = source.split("          # END existing sync PR recovery.", 1)[0]
        script = textwrap.dedent(source)
        result = subprocess.run(
            ["bash", "-euo", "pipefail", "-c", script + '\necho fallthrough=true >> "$GITHUB_OUTPUT"\n'],
            cwd=self.repo, env=dict(self.env, UPSTREAM_COMMIT=self.upstream,
                                    UPSTREAM_TAG="v0.13.0", BRANCH="sync/v0.13.0"),
            text=True, capture_output=True, timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return dict(line.split("=", 1) for line in self.output.read_text().splitlines())

    def test_existing_pr_resumes_verification_with_exact_head(self):
        outputs = self.recover()
        self.assertEqual(outputs, {
            "has_pr": "true", "branch": "sync/v0.13.0", "head": self.head, "pr": "12",
        })

    def test_new_main_changes_require_rebuilding_sync_branch(self):
        self.commit("new-mate.txt", "new mate customization")
        self.assertEqual(self.recover(), {"fallthrough": "true"})
        self.assertFalse(self.calls.exists())

    def test_missing_official_commit_requires_rebuilding_sync_branch(self):
        self.git("push", "--force", "origin", "main:sync/v0.13.0")
        self.assertEqual(self.recover(), {"fallthrough": "true"})
        self.assertFalse(self.calls.exists())

    def test_branch_without_open_pr_does_not_skip_pr_creation(self):
        self.env["TEST_PR"] = ""
        self.assertEqual(self.recover(), {"fallthrough": "true"})


class PerformancePolicyTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.repo = Path(temporary.name) / "repo"
        self.repo.mkdir()
        self.env = dict(os.environ, GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_NOSYSTEM="1")
        summary = mock.patch.dict(os.environ, GITHUB_STEP_SUMMARY="")
        summary.start()
        self.addCleanup(summary.stop)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Sync Test")
        self.git("config", "user.email", "sync-test@example.invalid")
        for path in (*policy.OFFICIAL_PERFORMANCE_PATHS[2:], "kernel/device.txt", "gpu/driver.txt", "app/camera.txt"):
            self.write(path, "base")
        self.commit("base")
        self.git("checkout", "-q", "-b", "official")
        for path in ("kernel/device.txt", "gpu/driver.txt", "app/camera.txt"):
            self.write(path, "official")
        self.commit("official release")
        self.upstream = self.git("rev-parse", "HEAD")
        self.git("checkout", "-q", "main")
        for path in ("kernel/device.txt", "gpu/mate-only.txt", "app/camera.txt"):
            self.write(path, "mate customization")
        self.commit("mate customization")
        self.base = self.git("rev-parse", "HEAD")
        self.remote = self.repo.parent / "remote.git"
        self.git("clone", "--bare", ".", str(self.remote))
        self.git("remote", "add", "origin", str(self.remote))

    def git(self, *args):
        return subprocess.check_output(
            ["git", *args], cwd=self.repo, env=self.env, text=True, stderr=subprocess.PIPE,
        ).strip()

    def write(self, name, content):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content + "\n", encoding="utf-8")

    def commit(self, message):
        self.git("add", ".")
        self.git("-c", "commit.gpgsign=false", "commit", "-q", "-m", message)

    def test_backup_is_pushed_and_repeated_runs_preserve_the_same_snapshot(self):
        ref = policy.backup("v0.13.0", self.repo)
        self.assertEqual(policy.backup("v0.13.0", self.repo), ref)
        self.assertEqual(self.git("rev-parse", "refs/tags/" + ref), self.base)
        self.assertEqual(self.git("ls-remote", "origin", "refs/tags/" + ref).split()[0], self.base)
        self.assertEqual(self.git("show", ref + ":app/camera.txt"), "mate customization")

    def test_official_performance_tree_removes_stale_patches_but_keeps_camera_conflict(self):
        ref = policy.backup("v0.13.0", self.repo)
        merge = subprocess.run(["git", "merge", "--no-ff", "--no-commit", "official"],
                               cwd=self.repo, env=self.env, capture_output=True, text=True)
        self.assertEqual(merge.returncode, 1, merge.stderr)
        policy.prefer_performance(self.upstream, ref, self.repo)
        self.assertEqual(self.git("diff", self.upstream, "--", *policy.OFFICIAL_PERFORMANCE_PATHS), "")
        self.assertEqual(self.git("diff", "--name-only", "--diff-filter=U"), "app/camera.txt")
        self.assertFalse((self.repo / "gpu/mate-only.txt").exists())
        self.assertEqual(self.git("show", ref + ":gpu/mate-only.txt"), "mate customization")
        self.assertEqual(self.git("rev-parse", "HEAD"), self.base)
        self.assertIn(ref, (self.repo / "build/upstream-sync-policy.md").read_text())

    def test_wrong_backup_is_rejected_before_changing_customizations(self):
        self.git("tag", "wrong-backup", self.upstream)
        with self.assertRaises(RuntimeError):
            policy.prefer_performance(self.upstream, "wrong-backup", self.repo)
        self.assertEqual((self.repo / "kernel/device.txt").read_text().strip(), "mate customization")

    def test_failed_remote_backup_stops_the_update(self):
        self.git("remote", "remove", "origin")
        with self.assertRaises(subprocess.CalledProcessError):
            policy.backup("v0.13.0", self.repo)
        self.assertEqual(self.git("rev-parse", "HEAD"), self.base)
        self.assertEqual((self.repo / "kernel/device.txt").read_text().strip(), "mate customization")


if __name__ == "__main__":
    unittest.main()
