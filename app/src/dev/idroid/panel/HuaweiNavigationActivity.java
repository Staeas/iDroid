// SPDX-License-Identifier: GPL-3.0-or-later
package dev.idroid.panel;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Context;
import android.os.Bundle;

/** Setup is shared by the tile's long press and Navigation and input settings. */
public final class HuaweiNavigationActivity extends Activity {
    @Override protected void attachBaseContext(Context base) { super.attachBaseContext(AppLanguage.wrap(base)); }

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        String command = "adb shell pm grant " + getPackageName() + " " + HuaweiNavigation.PERMISSION;
        new AlertDialog.Builder(this).setTitle(R.string.huawei_nav_title)
                .setMessage(HuaweiNavigation.state(this) < 0 ? getString(R.string.huawei_nav_unsupported)
                        : getString(R.string.huawei_nav_help, command))
                .setPositiveButton(android.R.string.ok, (dialog, which) -> finish())
                .setOnCancelListener(dialog -> finish()).show();
    }
}
