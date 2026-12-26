<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# Huawei navigation shortcut

On the tested Mate 40 Pro+ (NOP-AN00, Android 12 / EMUI 13),
`Settings.Secure.secure_gesture_navigation` exists and is `1` for gestures.
An ADB test wrote `0`, read it back, then restored the original `1` in a
`finally` block. This verifies setting access; physical gesture routing still
needs testing after installing the tile. Do not copy AOSP navigation-mode
values to this phone: its separate `navigation_mode` value is `100`.

Mate Panel's **System navigation gestures** Quick Settings tile reads and
toggles this existing Huawei key only. It never writes an absent key and is
unavailable on other manufacturers. Switching affects the whole system,
including side Back gestures, and selects button navigation when disabled.
It is not a bottom-only exclusion area. The tile observes system changes
only while its panel is visible; it does not keep a polling service running.

After installing, grant the optional permission once from the connected host:

```sh
adb shell pm grant dev.staeas.matepanel android.permission.WRITE_SECURE_SETTINGS
```

Then edit the Huawei Control Panel switches and add **System navigation
gestures**. Tap to toggle and tap again to restore. Long press opens setup
help, also available in Mate Panel **Settings > Navigation and input**.
The system's **Settings > System & updates > System navigation** remains
an independent way to restore gestures. The app does not automatically
change the setting on boot, launch, exit or upgrade.
