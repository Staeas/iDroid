# Building & Staging

How to build iDroid from source, package the Android APK, deploy from a computer with
`scripts/demo.sh`, and organize host-side firmware files under `work/`.

## Build requirements

- **macOS with Xcode:** the iOS SDK builds the components that run inside iOS
  (`guest/airdrop`, `guest/airplay`, `guest/audio`, `guest/camera`, `guest/cellular`, `guest/clipboard`, `guest/dns`, `guest/gamepad`, `guest/installer`, `guest/location`, `guest/maps`, `guest/panel`, `guest/share`, `guest/stopwatch`, `tests/guest`, and the Metal bundle).
- **Android SDK & NDK:** Android SDK (platform 37, build-tools) and NDK 29.
- **Build tools:** CMake, Ninja, a JDK, Go (see `tools/fwprep/go.mod`), and Python 3
  ([`uv`](https://github.com/astral-sh/uv) for `fw/isa_census.py`).
- **Firmware preparation:** `patch` and zlib headers (`patch zlib1g-dev` on Debian
  and Ubuntu). Xcode and the Android NDK ship zlib for their respective targets.
- **Device communication:** `adb`.
- **Hardware rendering (optional):** Rust via `rustup` (nightly toolchain pinned by
  `reims-vgpu` with target `aarch64-linux-android`). See [gpu/README.md](../gpu/README.md)
  for full GPU build prerequisites.

Environment variables used by the scripts:

| Variable | Purpose |
| --- | --- |
| `ANDROID_HOME` | Path to the Android SDK |
| `ANDROID_NDK` | Path to Android NDK 29 |
| `ANDROID_SERIAL` | Target `adb` device serial (default: `emulator-5554`) |

## Checking out on Windows

The repository carries a `.gitattributes` that keeps shell scripts, Python scripts, patches
(`gpu/patches/`) and the ABI test records in LF, so a Windows checkout with the default
`core.autocrlf=true` does not put a CR in a shebang line or a patch hunk.

A clone made before that file existed may still have CRLF in those files, and
`git add --renormalize .` does not fix that: it only re-applies the conversion to the index and
leaves the working-tree files as they are. After pulling the attributes, save any local work,
then make a fresh clone or add a new worktree (`git worktree add --detach ../idroid-lf HEAD`,
which works even when the branch is already checked out), and check with `git ls-files --eol`
that the covered files show `w/lf`. No configuration change or
normalization commit is needed.

## Building the APK

Build each component and pack the APK:

```sh
scripts/build.sh            # ikernel                   -> build/android/ikernel
scripts/build-camera.sh     # Camera2 guest provider  -> build/camera
scripts/build-airplay.sh    # AirPlay HEVC + CarPlay ftvc encoder -> build/guest-airplay
scripts/build-audio.sh      # the speaker's driver      -> build/guest-audio
scripts/build-gamepad.sh    # controller feedback      -> build/guest-gamepad
scripts/build-dns.sh        # DNS for Network.framework -> build/guest-dns
scripts/build-installer.sh  # IPA installer, Maps/share/sensors, stopwatch pair and Mac input agent -> build/guest-installer
scripts/build-location.sh   # the location daemon       -> build/guest-location
scripts/build-cellular.sh   # the mobile signal daemon  -> build/guest-cellular
scripts/build-apk.sh        # the Android app           -> build/apk/idroid.apk
```

`scripts/build-apk.sh` also compiles `tools/fwprep` for Android (with Go) and packs whatever
has been built of the other components; if a piece is missing, it prints what the APK will
lack.

To build the APK **with GPU hardware rendering**, fetch and build the GPU stack before
`scripts/build-apk.sh` (details in [gpu/README.md](../gpu/README.md)):

```sh
scripts/gpu-sources.sh      # clones & patches the pinned GPU sources under work/src
scripts/build-gpu.sh        # builds library, Metal bundle, and gpu-host -> build/gpu/
scripts/build.sh
scripts/build-audio.sh
scripts/build-gamepad.sh
scripts/build-dns.sh
scripts/build-installer.sh
scripts/build-apk.sh
```

> **Signing note:** The project's release signing key is private (`KNOWN-ISSUES.md`). Local
> builds use your local keystore; if you distribute a modified build, change the app name,
> package name, and icon as required by [TRADEMARKS.md](../TRADEMARKS.md).

### Mate Panel APK for the Mate 40 fork

The **Mate Panel APK** workflow builds and tests the Android app on a Linux
runner. It packages the open-source native libraries and guest components from
the exact [iDroid 0.13.0 release APK](https://github.com/tiann/iDroid/releases/tag/v0.13.0)
recorded in `scripts/mate-panel-apk.py`, without any Apple firmware. It rebuilds
`ikernel`, `fwprep`, and the GPU runtime from this fork's source. The assembler
checks the release APK's SHA-256 and verifies that other native sources still
match that release.

With the pinned APK available locally, use the toolchains above: Android SDK/NDK,
a JDK, Python 3, Go, CMake/Ninja and the pinned Rust toolchain. Xcode is needed
when the guest camera sources differ from the pinned release.

```sh
MATE_PANEL_RUNTIME_APK=/path/to/iDroid-v0.13.0.apk scripts/build-apk.sh
```

The result is `build/mate-panel-apk/Mate-Panel.apk`. Mate Panel has its own
Android package and a separate iOS setup. Shut down the guest before switching
between Mate Panel and iDroid so their displays and memory do not compete.

Local builds retain `build/mate-panel.keystore` for updates. CI builds and tests
with a temporary key. The release job signs the tested APK with the
base64-encoded `MATE_PANEL_KEYSTORE` Actions secret in a separate job, checks
that its public certificate matches installed Mate Panel updates, and updates
the SHA-256 file. Without that secret, builds remain available as test artifacts
but automatic merging and releases stop before changing `main`. The secret must
contain the base64 encoding of the existing `build/mate-panel.keystore`; a new
keystore would not update the app already installed on the phone.

### Bringing future iDroid releases into Mate Panel

Keep Mate Panel's changes as commits on the fork's `main` branch. Fetch the
official repository and merge its next release tag into that branch. Resolve
conflicts against both histories, then rebuild and test the Mate Panel APK.
For example, the 0.12.0 update used:

```sh
git fetch https://github.com/tiann/iDroid.git --tags
git merge --no-ff v0.12.0
```

For each new release, update the release commit and verified APK SHA-256 in
`scripts/mate-panel-apk.py`, plus the tag, download URL, and cache key in
`.github/workflows/mate-panel.yml`. If upstream changes a native component
that the Mate Panel workflow carries from the release APK, its source check
stops the build until that component is rebuilt or the package is repinned.
GPU changes must also be applied and saved through `scripts/gpu-sources.sh`.
The phone's rendering and camera behavior still need testing after each update.

`.github/workflows/sync-upstream.yml` checks for a newer official release every
six hours and creates a sync PR. Its reusable build checks source hygiene, the
photo scaler, the APK, and the Android tests. If those pass, the release job
signs the same tested APK, checks that `main` and the PR head have not changed,
then merges and publishes it. A merge conflict opens an issue. Failed builds or
missing signing credentials leave the PR open for repair.

Keep repository Issues enabled so sync conflicts can open their report. A
conflict also writes the complete file list to the run summary and an
`Upstream-Sync-Conflict` artifact; disabling Issues later produces a warning
with those fallback reports rather than losing the conflict information.
Authentication or API failures still fail the run and retain its report.
An existing sync PR is verified again on the next run when it includes the
current `main` and official release. If `main` advanced, the sync branch is
rebuilt against it instead.

### Mate update policy and source backups

Before each update attempt, the sync workflow pushes a complete source snapshot
as `mate-backup/UPSTREAM_TAG/MAIN_COMMIT`. This tag is never force-updated, and a
failed backup stops the attempt. Backups preserve the tracked source and commit
history, including customizations later replaced by an official implementation.

At the owner's request, `scripts/sync-upstream-policy.py` restores the complete
official `kernel/` and `gpu/` trees, plus their coupled `scripts/test-host.sh` and
`tests/guest/metalsurf.m` entry points, in the pending merge. Whole trees keep
patch series coherent and remove obsolete custom patches. Android identity,
camera, firmware preparation and other features retain normal merge rules.
Remaining conflicts produce a report instead of a release. Every resolved
update still needs the existing build, tests and signing checks before merging.
An official performance update can supersede a Mate workaround; device testing
is needed to determine which customizations should be reapplied.

The run summary, conflict issue and sync PR record the backup tag. Inspect an
older customization with `git show BACKUP_TAG:path/to/file` or compare it with
`git diff BACKUP_TAG -- path/to/file`. Restore a selected file for review with
`git restore --source BACKUP_TAG -- path/to/file`, then adapt and test it before
committing. Do not reset the entire branch to an older snapshot, which would
also discard the official update.

When camera sources and their build script exactly match the pinned official
release, both the ISP provider and native zoom helper are extracted from its
SHA-256-verified APK. These builds do not need a macOS runner. A source change
requires a rebuilt pair, cached together by source hash.

The camera provider is cached by source hash. A cache hit intentionally skips
`camera-provider`; that skipped ancestor must not suppress the release job.
The release condition uses an explicit status function and checks the four
required jobs individually, so successful cached builds still sign and publish.

Camera builds default to the `macos-15-intel` runner after repeated ARM runner
provisioning failures. Manual runs expose a `camera_runner` choice; reusable
callers can also supply it. The selected runner is included in the camera cache
key. Both Intel and ARM hosts cross-compile the same arm64e iOS target, and the
workflow verifies its architecture and ad hoc signature before uploading it.
Changing runners can avoid an unavailable pool, but cannot guarantee queue times.

Mate Panel keeps its own Android package ID and signing key. An update signed
with the same key installs over Mate Panel and retains its app data and prepared
iOS firmware; installing the official iDroid package is a separate operation.

## Deploying from a computer (`scripts/demo.sh`)

```sh
scripts/demo.sh             # install APK, stage firmware if needed, and open the app
scripts/demo.sh stop        # stop iOS and the app
```

What `scripts/demo.sh` does:

- Installs `build/apk/idroid.apk` over `adb` and launches `dev.idroid.panel`.
- If the app does not have a root yet, stages one into the app's data directory (the debug
  build is debuggable, so `run-as` can write there): copies the System volume from
  `/data/local/tmp/idroid/root` and creates a fresh Data volume from
  `work/rootfs/private/var`.
- On every run, regenerates the IOKit registry from `work/fw/dt/d27ap.dtree` and brings Data
  volume preparation (`fwprep data`) up to date.
- Lifts Android's child-process ("phantom process") limit with `device_config` (this is a
  device-wide setting and persists).

Marker files in the app's `files/` directory (useful during development):

| File | Effect |
| --- | --- |
| `files/setup-by-script` | Written by `demo.sh`; skips the first-run setup guide and boots directly |
| `files/setup-ignore-space` | Allows the first-run guide to proceed without the required free storage check |
| `files/no-gpu` | Forces CPU rendering even on a GPU-capable build/device |

## Host-side firmware files (`work/`)

Some host scripts expect the firmware (`iOS 27.2.1` / `24B156` for `iPhone14,7`) under the
git-ignored `work/` directory:

| Path | What | Used by |
| --- | --- | --- |
| `work/fw/24B156-iPhone14,7/…/dyld_shared_cache_arm64e*` | The shared cache as shipped in the IPSW | `scripts/sym.sh` |
| `work/cache/24B156/` | The prepared shared cache: `build/host/fwprep cache -from CACHE_DIR work/cache/24B156` (build host `fwprep` via `scripts/build-fwprep.sh host`) | `fwprep cache -patch-only` |
| `work/fw/dt/d27ap.dtree` | The phone's device tree | `scripts/boot.sh`, `scripts/demo.sh` |
| `work/rootfs/` | The unpacked root filesystem | `scripts/demo.sh` (when staging a root) |

### Inspecting IPSW images with `fwprep`

Use `scripts/build-fwprep.sh` for the host and Android builds. Both builds and the
Docker image use `tools/fwprep/with-apfs.sh` to apply `go-apfs.patch` to a temporary
copy of the module pinned in `go.mod`. This keeps the Go module cache intact.
Plain `go build` uses the upstream reader. To test the optimized reader locally,
run these commands in `tools/fwprep`.

```sh
./with-apfs.sh test ./...
./with-apfs.sh test -run '^TestReader' github.com/blacktop/go-apfs
```

`build/host/fwprep` (built by `scripts/build-fwprep.sh host`) can inspect and unpack AEA
archives, plain APFS images, and APFS-backed UDIF disk images (`.dmg`) directly on
macOS ([`ipsw`](https://github.com/blacktop/ipsw) works too):

```sh
build/host/fwprep ls IMAGE.aea [PATH]
build/host/fwprep extract IMAGE.aea DEST [PATH]
build/host/fwprep decrypt IMAGE.aea OUT
build/host/fwprep ota OTA.aea DEST [DEVICETREE]   # the System volume of a full OTA update
```

For a Mac download, **Settings → Apps and files → Extract apps from a DMG**
uses a separate command. Its first argument is the Mac instance directory,
the parent of `root`. The second is a filename in `root/Users/darwin/Downloads`.

```sh
build/host/fwprep mac-apps MAC_HOME Example.dmg
```

This creates `Downloads/Example/` containing the top-level application bundles.
Open that folder in Finder and double-click the app. The image is left in
place. An existing destination is never replaced. No app is launched by
extraction. The Mac instance reserves `mac-apps.new` for incomplete output.
The next extraction or deleting the Mac removes an interrupted copy.

The reader accepts unencrypted, single-file UDIF images with XML block tables,
HFS+/HFSX or one supported APFS volume. The input and extracted files are each
limited to 4 GiB in total. HFS+ files needing resource forks (other than those
of filesystem compression) or overflow extents and links leaving the bundle are
unsupported.
This does not mount the volume or run package installers. The firmware commands
above still require APFS for disk images.
