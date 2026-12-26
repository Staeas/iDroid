<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# Mate 40 Pro+ camera observations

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
