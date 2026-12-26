<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# Huawei navigation isolation investigation

The owner requires system bottom navigation to be disabled without showing a
three-button bar, while keeping the top Huawei Control Panel accessible.
Switching to button navigation does not meet that requirement. The tile added
in `0f23869a` has been withdrawn; its optional WRITE_SECURE_SETTINGS permission
and setup activity are removed as well. The camera optics correction remains.

## Device evidence

On the tested Mate 40 Pro+ (NOP-AN00, Android 12 / EMUI 13),
`Settings.Secure.secure_gesture_navigation` is `1` for gestures. Writing `0`
selects button navigation. A reversible ADB test verified setting readback and
restored the original value. Do not copy AOSP navigation-mode values to this
phone: its separate `navigation_mode` value is `100`.

A second reversible test used `cmd statusbar send-disable-flag home recents`.
The service accepted flags `0x01200000`, with `mDisabled2=0`; system gesture
navigation stayed enabled. The owner nevertheless confirmed that bottom
swipes could still leave Mate Panel or open recent apps. The flags were cleared
with `cmd statusbar send-disable-flag none`, and readback confirmed zero.
No experimental navigation setting remains enabled.

The inspected EMUI interface `HwWindowManager.setGestureNavMode(Context,
int, int, int)` separates left, right and bottom modes, but the inspected
GestureNavManager restricts bottom disabling to system/signature applications.
An ordinary app must not treat a successful API call as proof that the bottom
region stopped handling touches. The implementation reference was EMUI 11,
so the current phone still needs direct verification before using such an API.

Huawei's documented MDM `setGestureNavigationDisabled` requires device
management privileges and explicitly selects three-key navigation when disabled:
[Huawei reference](https://developer.huawei.com/consumer/en/doc/system-References/devicesettingsmanager-api-0000001053840696/).
It therefore does not meet the requested behavior either.

No verified implementation for the requested isolation is currently enabled.
Do not replace it with a navigation-mode toggle, immersive bar hiding or Screen
Pinning: those have different behavior and may also obstruct the top panel.
