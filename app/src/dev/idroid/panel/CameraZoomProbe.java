// SPDX-License-Identifier: GPL-3.0-or-later
package dev.idroid.panel;

import android.content.Context;
import android.hardware.camera2.CameraCharacteristics;
import android.hardware.camera2.CameraManager;
import android.util.SizeF;

import java.io.DataInputStream;
import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.io.PrintWriter;
import java.util.Arrays;
import java.util.Locale;
import java.util.function.Supplier;

/** Correlate guest zoom with the active Android source and measured sensor geometry. */
final class CameraZoomProbe {
    static void serve(Context context, InputStream input, Supplier<String> active) throws IOException {
        File path = new File(Kernel.home(context), "camera-zoom-host.log");
        try (PrintWriter log = new PrintWriter(path, "UTF-8")) {
            log.println("Mate camera zoom bridge v1 (observation only)");
            CameraManager manager = context.getSystemService(CameraManager.class);
            if (manager != null) {
                for (String id : new String[]{"0", "2", "4", "6", "7"}) {
                    try {
                        CameraCharacteristics c = manager.getCameraCharacteristics(id);
                        SizeF sensor = c.get(CameraCharacteristics.SENSOR_INFO_PHYSICAL_SIZE);
                        float[] focal = c.get(CameraCharacteristics.LENS_INFO_AVAILABLE_FOCAL_LENGTHS);
                        float[] apertures = c.get(CameraCharacteristics.LENS_INFO_AVAILABLE_APERTURES);
                        log.println("sensor " + id + " size-mm=" + sensor + " focal-mm="
                                + Arrays.toString(focal) + " aperture=" + Arrays.toString(apertures));
                    } catch (Exception e) {
                        log.println("sensor " + id + " unavailable: " + e.getClass().getSimpleName());
                    }
                }
            }
            log.flush();
            DataInputStream in = new DataInputStream(input);
            for (int count = 0; count < 120; ++count) {
                CameraZoomObservation sample = CameraZoomObservation.read(in);
                log.printf(Locale.ROOT, "sample %d ui=%.6f total=%.6f crop=%.6fx%.6f active=%s%n",
                        sample.sequence, sample.ui, sample.total, sample.width, sample.height, active.get());
                log.flush();
            }
        }
    }
}
