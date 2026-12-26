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
any controls. `guest/camera/zoom-trace.m` writes at most 512 lines and 120 samples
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
