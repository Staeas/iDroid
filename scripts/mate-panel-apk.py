# SPDX-License-Identifier: GPL-3.0-or-later
"""Prepare Mate Panel's Android identity and package the pinned upstream runtime."""

import hashlib
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ANDROID_NS = "http://schemas.android.com/apk/res/android"
APP_ID = "dev.staeas.matepanel"
SOURCE_PACKAGE = "dev.idroid.panel"
RUNTIME_TAG = "v0.12.0"
RUNTIME_URL = f"https://github.com/tiann/iDroid/releases/download/{RUNTIME_TAG}/iDroid-{RUNTIME_TAG}.apk"
BASE_COMMIT = "84de598348e94b9dc246fa59b4b42888b4da8d51"
RUNTIME_SHA256 = "3990d036f47aebf5391faa9812a79b5ca5a536f70c7f93c8b4c9f528ff3fada8"


def verified_runtime(path):
    with path.open("rb") as source:
        digest = hashlib.sha256()
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    if digest.hexdigest() != RUNTIME_SHA256:
        raise SystemExit("Mate Panel needs the pinned upstream APK for " + BASE_COMMIT)


def prepare(runtime, output):
    verified_runtime(runtime)
    # The libraries and guest components carried over from the pinned APK
    # must still match its source. build-apk.sh rebuilds ikernel, fwprep and
    # the host graphics runtime. The pinned guest graphics bundle uses the
    # same reims-vgpu sources and wire protocol.
    native_inputs = [
        "app/jni", "guest", "gpu", "tools/display-relay.c",
        "scripts/build-*.sh", "scripts/gpu-sources.sh",
        ":(exclude)guest/camera",
        ":(exclude)scripts/build-camera.sh",
        ":(exclude)gpu/README.md", ":(exclude)gpu/perf",
        ":(exclude)gpu/patches/metal2vulkan",
        ":(exclude)scripts/build-apk.sh", ":(exclude)scripts/build.sh",
        ":(exclude)scripts/build-fwprep.sh",
    ]
    if subprocess.run(["git", "diff", "--quiet", BASE_COMMIT, "--", *native_inputs]).returncode:
        raise SystemExit("Native inputs differ from the pinned runtime. Build matching native components first.")

    ET.register_namespace("android", ANDROID_NS)
    android = "{" + ANDROID_NS + "}"
    manifest = ET.parse("app/AndroidManifest.xml")
    manifest.getroot().set("package", APP_ID)
    application = manifest.getroot().find("application")
    application.set(android + "label", "Mate Panel")
    component_tags = {"application", "activity", "activity-alias", "service", "receiver", "provider"}
    for element in application.iter():
        if element.tag in component_tags:
            name = element.get(android + "name", "")
            if name.startswith("."):
                element.set(android + "name", SOURCE_PACKAGE + name)
        for prop in ("authorities", "taskAffinity"):
            value = element.get(android + prop, "")
            if value.startswith(SOURCE_PACKAGE + "."):
                element.set(android + prop, APP_ID + value[len(SOURCE_PACKAGE):])
    manifest.write(output / "AndroidManifest.xml", encoding="utf-8", xml_declaration=True)

    res = output / "res"
    shutil.copytree("app/res", res)
    shutil.copyfile("app/branding/mate-panel.xml", res / "mipmap-anydpi-v26/ic_launcher.xml")
    shortcuts = res / "xml/shortcuts.xml"
    shortcuts.write_text(shortcuts.read_text(encoding="utf-8").replace(
        f'android:targetPackage="{SOURCE_PACKAGE}"', f'android:targetPackage="{APP_ID}"'
    ), encoding="utf-8")


def add_runtime(runtime, output):
    verified_runtime(runtime)
    replacements = {
        "assets/camera/ISP.mediacapture": Path("build/camera/ISP.mediacapture"),
        "lib/arm64-v8a/libikernel.so": Path("build/android/ikernel"),
        "lib/arm64-v8a/libfwprep.so": Path("build/android/fwprep"),
        "lib/arm64-v8a/libreims_vgpu.so": output / "libreims_vgpu.so",
        "lib/arm64-v8a/libreims_vgpu_compile.so": output / "libreims_vgpu_compile.so",
    }
    with zipfile.ZipFile(runtime) as source, zipfile.ZipFile(output / "base.apk", "a") as target:
        for entry in source.infolist():
            if not entry.is_dir() and entry.filename.startswith(("assets/", "lib/arm64-v8a/")):
                replacement = replacements.get(entry.filename)
                data = replacement.read_bytes() if replacement else source.read(entry)
                target.writestr(entry, data)


def print_info():
    print(f"tag={RUNTIME_TAG}")
    print(f"url={RUNTIME_URL}")
    print(f"commit={BASE_COMMIT}")
    print(f"sha256={RUNTIME_SHA256}")


if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1] == "info":
        print_info()
    elif len(sys.argv) == 4 and sys.argv[1] in {"prepare", "add-runtime"}:
        operation = prepare if sys.argv[1] == "prepare" else add_runtime
        operation(Path(sys.argv[2]), Path(sys.argv[3]))
    else:
        raise SystemExit("Usage: mate-panel-apk.py info | prepare|add-runtime UPSTREAM_APK BUILD_DIRECTORY")
