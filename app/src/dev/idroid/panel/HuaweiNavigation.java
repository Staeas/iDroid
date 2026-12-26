// SPDX-License-Identifier: GPL-3.0-or-later
package dev.idroid.panel;

import android.content.Context;
import android.content.pm.PackageManager;
import android.os.Build;
import android.provider.Settings;

/** EMUI's observed navigation switch; never invent or overwrite other vendor settings. */
final class HuaweiNavigation {
    static final String KEY = "secure_gesture_navigation";
    static final String PERMISSION = "android.permission.WRITE_SECURE_SETTINGS";

    static int state(Context c) {
        if (!"HUAWEI".equalsIgnoreCase(Build.MANUFACTURER)) return -1;
        String value = Settings.Secure.getString(c.getContentResolver(), KEY);
        return "1".equals(value) ? 1 : "0".equals(value) ? 0 : -1;
    }

    static boolean allowed(Context c) {
        return c.checkSelfPermission(PERMISSION) == PackageManager.PERMISSION_GRANTED;
    }

    static boolean toggle(Context c) {
        int before = state(c);
        if (before < 0 || !allowed(c)) return false;
        int after = 1 - before;
        return Settings.Secure.putInt(c.getContentResolver(), KEY, after) && state(c) == after;
    }
}
