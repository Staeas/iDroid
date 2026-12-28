<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# Mate 40 Pro+ camera observations

## v0.13.0 integration

The official v0.13.0 camera provider and CameraZoom helper replace the experimental
ISP source-crop implementation. The official helper splits zoom into host Camera2
zoom and any residual guest crop, including exponential ramps. Keeping the old
provider crop as well would risk applying zoom twice. The bounded old ISP trace
injection and its unused crop helper are retired; their sources remain in the
pre-update backup tag. IMZ1 host diagnostics remain a separate message type on
mode 10, never an encoder or zoom command.

Mate's four manual rear choices (0/4/6/7), physical-main optics metadata,
3264x2448 still preference and initial 1x cache patches remain. The cache refresh
version is `phone-16-mate`; the official layout, subject-mask and video-export
patches remain alongside the Mate zoom defaults. Siri's local App Intents and
speech jobs remain on demand with the official daemon lifecycle changes.

The v0.13.0 kernel and GPU are the base. The existing camera JPEG user client,
completed CPU-surface-write publication and guest memory-pressure notification
compatibility are carried forward rather than deleting their regression tests.
Other memory-reclaim and GPU improvements use the official implementations.

The Mate APK carries both the ISP provider and native zoom helper. Exact camera
source matches reuse both from the verified official APK, avoiding macOS runner
provisioning. Modified camera sources require compiling and validating both.
AirDrop's Android provider uses the installed package name so it resolves in
Mate Panel; Quick Share availability still depends on the phone's installed
services. The existing Android export/folder tools remain available.

Device validation after installation: fresh Photo opens at 1x; exercise 1x ->
2x -> 5x -> 1x, compare a still and video with the preview, and check a saved
Live Photo and each manual rear lens. Also check Photos and both screen
orientations, Safari, and Android export. Automatic switching of all four Mate
sensors is not established by this source merge and still needs phone testing.


This fork's tested Huawei NOP-AN00 firmware exposes logical rear Camera2 ID `0`
and rear physical IDs `2` (main), `4` (ultra wide), `6` (telephoto), and `7`
(periscope telephoto). A device probe opened each physical ID. The owner reported
successful viewfinder and capture with all four choices in Mate Panel `2769e58c`.
The main choice uses logical ID `0` for Huawei's image processing. The other
choices use IDs `4`, `6`, and `7` as the existing iOS **Back Camera** source.
Changing a choice takes effect after iOS restarts; the iOS zoom label does not
identify the selected physical lens.

An earlier experiment (`a98669e7`) appended synthetic telephoto devices to
the iPhone14,7 D27 capture profile. On this firmware, `cameracaptured` then
repeatedly raised an `NSInvalidArgumentException` while adding a nil object to
an `NSMutableSet`, and the iOS screen stopped responding. `560775ac` restored
the stable profile. Do not add independent devices to that profile without
evidence that the firmware can initialize them.

Diagnostic Mate Panel `69a28d62` recorded the ISP provider's stream property
reads and writes while the owner used the iOS Camera zoom controls. The
viewfinder visibly zoomed, but the provider saw no zoom-related property; its
record contained output configuration, frame rate, and format properties.
Android's camera service recorded only one selected Camera2 ID at a time.
The observed zoom is consistent with downstream digital cropping. Its value
is not available through the current provider `copy` and `set` methods.

Native in-camera optical switching needs an observed zoom control path above
the ISP provider and a stable way to route each physical sensor through the
guest's capture session. Smooth transitions also need compatible live frame
geometry and a tested handoff. The current D27 profile has Back Camera, Back
Ultra Wide Camera, and Back Dual Wide Camera, but no telephoto devices. Merely
reporting a newer iPhone model does not provide a matching capture profile or
replace the installed iPhone14,7 firmware. The iPhone 16 Pro Max itself has
three rear physical cameras ([Apple specifications](https://support.apple.com/en-us/121032)).

The ISP-property diagnostic was removed after that test. The next diagnostic
observes the preview sink above the ISP boundary: it inventories loaded BW
zoom/crop interfaces and samples numeric crop/zoom attachments without replacing
any controls. `guest/camera/zoom-trace.m` writes at most 2048 lines and 120 samples
(no more than two samples per second) to
`/var/mobile/Media/mate-camera-zoom.log`. It records no image data. After installing,
open Camera and exercise the zoom dial during the first minute of preview; the
trace can then be read with `adb shell run-as dev.staeas.matepanel cat
files/root/private/var/mobile/Media/mate-camera-zoom.log`.

The owner's 34.57-second screen recording `test0.mp4` shows the stock zoom dial
changing the viewfinder at 1x, 2x, 3.5x and 5x. The recording is about 7 fps;
its cadence cannot establish the camera preview's frame rate or prove physical
lens switching. The recording is user material and must not be committed.
The working manual lens selection remains the supported path until a control
handoff has been observed and tested.

## Observed zoom metadata and host correlation

The owner's test on `82f51618` exposed numeric `UIZoomFactor` and
`TotalZoomFactor` attachments at the image queue sink. At a total zoom of
4.99803448, `MetadataDictionary/FinalCropRectFromSource` had width and height
0.200078652. Their reciprocal tracks the requested zoom. This establishes a
readback path; it does not establish a pre-scaler control or a crop override.
Applying the same zoom in Camera2 would therefore risk a second zoom downstream.

The next build forwards these observations at most twice a second over the
camera bridge's observation-only mode 10. Its 24-byte little-endian packet is
`uint32 magic (0x315A4D49), uint32 sequence, float ui, float total, float cropWidth,
float cropHeight`. Only cameracaptured may open `/dev/idroid-camera-zoom`.
Android writes `files/camera-zoom-host.log`, including the active stream's
Camera2 ID and the measured focal lengths, sensor sizes and apertures of the
known Mate sensors. The handler never changes a capture request or opens a
sensor. Work runs off the preview thread and the trace stops after 120 samples.

Test after installing: open Camera, move the native dial through 1x, 2x, 5x,
then back to 1x within the first minute. Read both logs to verify transport and
identify a crop-compensated handoff before enabling automatic physical switching.

The host trace on `61ee49c3` confirmed delivery: UI/total zoom started at 2,
reached 1 and 5, and the active stream stayed at rear Camera2 ID `0`.
It also exposed a calibration mismatch: logical ID `0` lists focal lengths
`[3.46, 6.67]` mm, while physical main ID `2` reports `6.67` mm and ultra-wide
ID `4` reports `3.46` mm. Taking the logical array's first value mislabeled
the main stream's optics. The next build keeps logical ID `0` and its stream
dimensions, but uses physical main ID `2` for optical metadata. The owner's
report that ordinary Photo always opens at 2x remains a device validation
item; correcting this metadata must not be reported as a verified default-zoom
fix before a fresh launch is checked.

## Explicit initial zoom and the native source control

The 24B156 CameraUI default-zoom routine calls
`CAMCaptureCapabilities._forcedInitialZoomDisplayFactor` near the end of its
device/mode selection. A positive display factor overrides the default;
subsequent dial and pinch changes use separate methods. The phone cache patch
version `phone-12` supplies a clean-room constant-return implementation with
factor `1.0`, guarded by the SHA-256 of the original getter. Existing roots
receive it through fwprep's incremental job-time cache refresh. This is an
explicit initial-zoom change; the optics correction alone was not a verified
fix. Check a fresh ordinary Photo launch and subsequent zoom interaction on
the owner's phone before declaring the behavior fixed.

The owner's `095b6dd4` test still opened ordinary Photo at 2x, with manual zoom
working. Read-only inspection confirmed `phone-12` and the constant-return
getter were installed, and main optics reported 6.67 mm. Thus installation
and optics were not the missing step. Version `phone-13` moves the default
override to the two `CAMViewfinderViewController` default graph-zoom entry
points (with and without capture orientation), returning source zoom 1 after
the display-to-source conversion layer. The earlier display getter is retained
for incremental patch compatibility. This remains pending a fresh-launch
device test, including an explicit manual zoom afterwards.

Further read-only interface analysis on the owner's installed firmware found
`BWFigVideoCaptureStream.isCMIOZoomFactorSupported`, `setCmioZoomFactor:` and
`cmioZoomFactor`. The support check looks for **CMIOVideoZoomFactor** in the
stream's supported-property dictionary, and the setter/getter use that same
numeric property. Our ISP provider does not currently advertise it, explaining
why prior ISP property tracing missed the native zoom path. These interface
names and the property contract were observed at the installed firmware
boundary; no firmware implementation is included here.

The next optical-routing stage must implement that source-level control in
both the ISP provider and Camera2, with actual applied-zoom feedback, before
advertising support. Merely adding the property would make the firmware
believe source zoom is implemented while leaving the image unzoomed. The
observation-only mode 10 is not a substitute for that control. Physical
handoffs also need fixed output geometry, shutter coordination, hysteresis,
and native zoom-range coverage for the periscope before four-lens automatic
switching can be enabled.

## Source-control validation build

The owner confirmed that `phone-13` reaches 1x, but sees a correction animation
after Camera opens. `phone-14` also supplies 1 at the earlier
`CAMUserPreferences.defaultZoomFactorForGraphConfiguration:captureOrientation:outputToExternalStorage:`
boundary so graph creation and later viewfinder defaults agree. The original
entry is SHA-256 guarded; the replacement is an authored constant-return leaf.
The disappearance of the startup correction still needs a device test.

The provider now implements the observed numeric `CMIOVideoZoomFactor` contract
on the existing Back Camera port, with finite factors from 1 through 16. It
crops each input frame once before filling Fig's enabled output pools, using
one zoom snapshot for that frame's consumers. Preview, video and stills use the
same source control. Stills retain their shutter-time factor in a bounded queue,
so a later dial change does not change a delayed photo's crop. The getter reports
the last zoom actually applied to live output, rather than an unapplied request.
Front and ultra-wide ports keep the
previous path. No extra full-frame buffer or GPU conversion is introduced.

This is a validation step **before physical handoff**: Android still uses the
manually selected sensor. The existing graph trace now records `source requested`
and `applied` alongside UI/total zoom and downstream crop. The required test is
1x -> 2x -> 5x -> 1x, including a still and a short recording. Confirm that 2x
looks like 2x rather than 4x, that the downstream graph accounts for source zoom,
and that returning to 1x restores the initial framing. If the property is never
written or the graph still crops twice, fix that contract before routing sensors.

On the phone guest, MainActivity requests Android's jump-cut window rotation.
It also marks that window fullscreen, as required by the
[Android rotation-animation contract](https://developer.android.com/reference/android/view/WindowManager.LayoutParams#rotationAnimation).
Android's full-window screenshot animation otherwise spins Camera's preview and
the portrait Home Screen even though iOS handles its own orientation events.
Only the host transition is changed; orientation reports, panel geometry and
iOS's own control/layout animations continue as before.

The owner tested `259142fd`: startup and manual zoom work, and saved photos and
video match preview. The trace nevertheless kept source zoom at 1 for all 120
samples while UI/total zoom reached 3. This does **not** validate native source
control: the observed UI path still bypasses it. Supported-property/read/write
counters were prepared to distinguish discovery from actual use, but deferred
after the Intel macOS build remained queued without a runner. The display/Photos
repair build keeps the exact provider sources tested on `259142fd`, whose matching
cached component is available. Existing UI/total/source observations remain.
Physical routing remains disabled until that control path is proven.

## Built-in ISP zoom control (after the display repair)

The owner confirmed that `df067bf1` fixes landscape black screens and green
full-size Photos images, with Live Photo playback intact. Read-only call tracing
on that build then observed native `BWFigVideoCaptureDevice.setISPZoomFactor:totalZoomFactor:`
receiving **2.13320589 for both arguments** during a real zoom-dial gesture.
Its device-level CMIO-support flag was already true. Thus advertising
`CMIOVideoZoomFactor` had been discovered; a missing discovery check was not the
remaining problem.

The built-in ISP request path separately checks the stream's supported-property
dictionary for **ZoomFactor** before forwarding a numeric value through
`setProperty:value:`. That property was absent from our provider. This explains
why the graph could calculate source zoom while the provider remained at 1.
These names and value types were observed at the installed firmware's interface;
no firmware implementation is included here.

The provider now accepts and advertises `ZoomFactor` on the existing Back Camera
stream. It aliases the same validated, frame-snapshotted source crop as
`CMIOVideoZoomFactor`. Each emitted back-camera frame also describes its applied
crop in `MetadataDictionary/FinalCropRect` (`X`, `Y`, `Width`, `Height`). The
firmware's consumer uses a unit rectangle by default; its width and height are
normalized. The provider reports the actual even-pixel crop relative to its
unzoomed aspect crop, including separate preview/still input dimensions. This
feedback is needed for downstream crop compensation; a number reported only by
the property getter cannot describe a delayed still. The existing shutter-time
snapshot remains attached to that still's pixels and crop metadata.

Trace v4 retains the first-minute sampling limit and adds separate ISP/CMIO write
counters. After installing, open Camera and exercise **1x -> 2x -> 5x -> 1x**
during the first minute, then compare a still and a short recording with preview.
Verify that ISP writes increase, applied source zoom changes, downstream cropping
accounts for the reported source crop, and returning to 1x restores framing.
These are device validation items, not verified outcomes of host geometry tests.
Automatic physical routing remains disabled in this build while this missing
native control contract is validated.

### Validation of dfb96e62 and the ISP limit

The owner reported normal 1x -> 2x -> 5x -> 1x interaction and matching saved
photos/video, but no visible change from the previous build. Trace v4 explains
this: UI/total reached 5, while source requested/applied stayed at 1. ISP and
CMIO write counters increased only during stream setup/reconfiguration; this
does not validate source zoom during a dial gesture.

A short native request snapshot recorded ISP/total 1.02636647 with all six
over-capture, smart-framing, stereo, secure-capture and zoom-PIP guards clear.
The device's maximum ISP zoom was **1.0**. Its initialization queries the
supported stream property **MaxZoomFactor** using `getPropertyIfSupported:error:`;
when that property is absent it uses 1. The provider had not supplied it.
It now advertises that property on the supported Back Camera stream and returns
the same 16x limit used by its source-crop validator. Front and ultra-wide
streams retain their original property support. This is a declared source-crop
range, not an optical range or a change to the stock Camera dial's maximum.
After installing, repeat the dial test during the first minute and verify that
source requested/applied actually leave 1, with correct downstream compensation
and matching still/video framing, before enabling physical handoffs.

### Camera control-panel display investigation

On the same build, the ordinary More panel displays its glass background and
Edit button but loses its controls; entering Edit displays the available
controls normally. The owner also sees controls during dismissal. Restarting
Camera did not fix the ordinary panel. Short compositor traces contain the
offscreen content and mask passes, but their shader names were not retained
because tracing was enabled after those pipelines were created. The panel
problem remains unresolved; none of the temporary RenderBox, SDF-cache,
flattening or culling overrides tested live is included in the product.

The verified Mate/PanVK startup profile temporarily enables `--trace-pipelines`
to record pipeline IDs and vertex/fragment entry names from boot. It does not
enable per-frame command/draw tracing or record image pixels. This provides
names for a subsequent short pass capture without changing rendering features;
remove the diagnostic once the faulty program is identified. After installing,
open More, enter Edit, cancel editing, then dismiss More. No customization or
photo/video deletion is needed for this comparison.

The camera-provider CI job initially moved to `macos-15` (Apple Silicon) after
an Intel queue stall. Run 52117855916 then failed twice before any build step:
GitHub reported that no hosted runner acquired the job and annotated ARM pool
capacity constraints. The default is now `macos-15-intel`, with a `camera_runner`
input for manual and reusable runs and a cache key scoped to that runner. Both
host architectures cross-compile arm64e with the iOS SDK; the workflow verifies
the output architecture and signature. This offers another runner pool without
changing camera behavior, but it does not guarantee queue times.

The same test removed the host rotation animation but exposed residual label
flicker and black application content after turns. The phone guest now keeps the
Android window and its panel in portrait coordinates. Gravity, remapped into the
guest's portrait sensor frame, supplies upright UIDeviceOrientation independently
of the host window, with a diagonal hysteresis band and the existing face-up/down
handling. iOS retains responsibility for scene and Camera-control orientation;
the Android auto-rotate preference is still synchronized to the guest's lock.
Tablet and other guest display paths remain display-driven. The motion and lock
state tests pass; physical orientation and the disappearance of black content
still need the owner's device test after installing.
