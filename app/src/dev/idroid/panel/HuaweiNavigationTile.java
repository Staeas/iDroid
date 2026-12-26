// SPDX-License-Identifier: GPL-3.0-or-later
package dev.idroid.panel;

import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.database.ContentObserver;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.service.quicksettings.Tile;
import android.service.quicksettings.TileService;
import android.widget.Toast;

/** The Huawei Control Panel tile reflects the system state, not a saved app toggle. */
public final class HuaweiNavigationTile extends TileService {
    private final ContentObserver observer = new ContentObserver(new Handler(Looper.getMainLooper())) {
        @Override public void onChange(boolean selfChange) { refresh(); }
    };
    private boolean watching;

    @Override public void onStartListening() {
        super.onStartListening();
        if (!watching) {
            getContentResolver().registerContentObserver(Settings.Secure.getUriFor(HuaweiNavigation.KEY),
                    false, observer);
            watching = true;
        }
        refresh();
    }

    @Override public void onStopListening() {
        if (watching) getContentResolver().unregisterContentObserver(observer);
        watching = false;
        super.onStopListening();
    }

    private void refresh() {
        Tile tile = getQsTile();
        if (tile == null) return;
        Context text = AppLanguage.wrap(this);
        int state = HuaweiNavigation.state(this);
        boolean ready = state >= 0 && HuaweiNavigation.allowed(this);
        tile.setLabel(text.getString(R.string.huawei_nav_title));
        tile.setState(ready && state == 1 ? Tile.STATE_ACTIVE : Tile.STATE_INACTIVE);
        if (Build.VERSION.SDK_INT >= 29)
            tile.setSubtitle(text.getString(!ready ? R.string.huawei_nav_setup
                    : state == 1 ? R.string.huawei_nav_on : R.string.huawei_nav_off));
        tile.updateTile();
    }

    @Override public void onClick() {
        super.onClick();
        if (isLocked()) unlockAndRun(this::toggle);
        else toggle();
    }

    private void toggle() {
        if (!HuaweiNavigation.allowed(this) || HuaweiNavigation.state(this) < 0) {
            Intent intent = new Intent(this, HuaweiNavigationActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            if (Build.VERSION.SDK_INT >= 34)
                startActivityAndCollapse(PendingIntent.getActivity(this, 0, intent,
                        PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT));
            else startActivityAndCollapse(intent);
            return;
        }
        try {
            if (!HuaweiNavigation.toggle(this)) throw new IllegalStateException("navigation state unchanged");
        } catch (RuntimeException e) {
            Toast.makeText(AppLanguage.wrap(this), R.string.huawei_nav_failed, Toast.LENGTH_LONG).show();
        }
        refresh();
    }
}
