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

The diagnostic provider and its macOS build job were removed after the test;
the working manual lens selection remains the supported path.
