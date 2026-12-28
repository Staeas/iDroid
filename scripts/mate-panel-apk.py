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
RUNTIME_TAG = "v0.13.0"
RUNTIME_URL = f"https://github.com/tiann/iDroid/releases/download/{RUNTIME_TAG}/iDroid-{RUNTIME_TAG}.apk"
BASE_COMMIT = "4303b0f16d2c339d9c2df44ad9711fa0fa5d4673"
RUNTIME_SHA256 = "15ce45c1636adc0d69777b6eaf7499c42d876cc20ae7d689790e86d81407ef68"


def camera_matches_runtime():
    return subprocess.run([
        "git", "diff", "--quiet", BASE_COMMIT, "--", "guest/camera", "scripts/build-camera.sh",
    ]).returncode == 0


def extract_camera(runtime, output):
    if not camera_matches_runtime():
        raise SystemExit("Camera sources differ from the pinned runtime; compile the camera components.")
    verified_runtime(runtime)
    with zipfile.ZipFile(runtime) as source:
        binaries = {
            "ISP.mediacapture": source.read("assets/camera/ISP.mediacapture"),
            "idroid-camera-zoom.dylib": source.read("assets/daemons/idroid-camera-zoom.dylib"),
        }
    output.mkdir(parents=True, exist_ok=True)
    for name, data in binaries.items():
        (output / name).write_bytes(data)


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
        "assets/daemons/idroid-camera-zoom.dylib": Path("build/camera/idroid-camera-zoom.dylib"),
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
    print(f"camera_from_runtime={str(camera_matches_runtime()).lower()}")


if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1] == "info":
        print_info()
    elif len(sys.argv) == 4 and sys.argv[1] in {"prepare", "add-runtime", "extract-camera"}:
        operation = {"prepare": prepare, "add-runtime": add_runtime,
                     "extract-camera": extract_camera}[sys.argv[1]]
        operation(Path(sys.argv[2]), Path(sys.argv[3]))
    else:
        raise SystemExit("Usage: mate-panel-apk.py info | prepare|add-runtime|extract-camera UPSTREAM_APK BUILD_DIRECTORY")
