# SPDX-License-Identifier: GPL-3.0-or-later
"""Reject stale native camera reuse and verify both pinned camera assets are carried."""

import hashlib
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock
import zipfile


spec = importlib.util.spec_from_file_location("mate_panel_apk", Path(__file__).with_name("mate-panel-apk.py"))
mate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mate)


class PinnedCameraTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        previous = Path.cwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir, previous)
        self.git("init", "-q")
        (self.root / "guest/camera").mkdir(parents=True)
        (self.root / "scripts").mkdir()
        (self.root / "guest/camera/provider.m").write_text("original camera\n")
        (self.root / "scripts/build-camera.sh").write_text("original build script\n")
        self.git("add", ".")
        self.git("commit", "-q", "-m", "official baseline")
        base_patch = mock.patch.object(mate, "BASE_COMMIT", self.git("rev-parse", "HEAD").strip())
        base_patch.start()
        self.addCleanup(base_patch.stop)
        self.apk = self.root / "runtime.apk"
        with zipfile.ZipFile(self.apk, "w") as archive:
            archive.writestr("assets/camera/ISP.mediacapture", b"pinned ISP")
            archive.writestr("assets/daemons/idroid-camera-zoom.dylib", b"pinned zoom")
        digest_patch = mock.patch.object(mate, "RUNTIME_SHA256", hashlib.sha256(self.apk.read_bytes()).hexdigest())
        digest_patch.start()
        self.addCleanup(digest_patch.stop)

    def git(self, *args):
        return subprocess.check_output([
            "git", "-c", "user.name=Camera Test", "-c", "user.email=camera-test@example.invalid",
            "-c", "commit.gpgsign=false", *args,
        ], text=True, env=dict(os.environ, GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_NOSYSTEM="1"))

    def test_exact_sources_extract_both_camera_binaries(self):
        mate.extract_camera(self.apk, self.root / "output")
        self.assertEqual((self.root / "output/ISP.mediacapture").read_bytes(), b"pinned ISP")
        self.assertEqual((self.root / "output/idroid-camera-zoom.dylib").read_bytes(), b"pinned zoom")

    def test_custom_camera_source_requires_recompilation(self):
        (self.root / "guest/camera/provider.m").write_text("custom camera\n")
        with self.assertRaises(SystemExit):
            mate.extract_camera(self.apk, self.root / "output")
        self.assertFalse((self.root / "output").exists())

    def test_custom_build_script_requires_recompilation(self):
        (self.root / "scripts/build-camera.sh").write_text("custom build flags\n")
        self.assertFalse(mate.camera_matches_runtime())

    def test_new_staged_camera_header_requires_recompilation(self):
        (self.root / "guest/camera/new.h").write_text("new capture contract\n")
        self.git("add", "guest/camera/new.h")
        self.assertFalse(mate.camera_matches_runtime())

    def test_android_customizations_do_not_require_camera_recompilation(self):
        (self.root / "app").mkdir()
        (self.root / "app/camera.txt").write_text("Mate physical camera selection\n")
        self.git("add", "app")
        self.assertTrue(mate.camera_matches_runtime())

    def test_changed_apk_is_rejected_before_extracting_files(self):
        with self.apk.open("ab") as archive:
            archive.write(b"changed")
        with self.assertRaises(SystemExit):
            mate.extract_camera(self.apk, self.root / "output")
        self.assertFalse((self.root / "output").exists())


if __name__ == "__main__":
    unittest.main()
