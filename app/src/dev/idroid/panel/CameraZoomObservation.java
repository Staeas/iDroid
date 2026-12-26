// SPDX-License-Identifier: GPL-3.0-or-later
package dev.idroid.panel;

import java.io.DataInputStream;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;

/** Versioned, read-only zoom telemetry; this packet never changes a capture request. */
final class CameraZoomObservation {
    static final int MAGIC = 0x315A4D49; // IMZ1, little endian
    final int sequence;
    final float ui, total, width, height;

    private CameraZoomObservation(ByteBuffer b) throws IOException {
        if (b.getInt() != MAGIC) throw new IOException("unknown camera zoom packet");
        sequence = b.getInt();
        ui = b.getFloat();
        total = b.getFloat();
        width = b.getFloat();
        height = b.getFloat();
        if (sequence <= 0 || !positive(ui, 100) || !positive(total, 100)
                || !positive(width, 2) || !positive(height, 2))
            throw new IOException("invalid camera zoom geometry");
    }

    private static boolean positive(float value, float limit) {
        return value > 0 && value <= limit; // also rejects NaN and infinity
    }

    static CameraZoomObservation read(DataInputStream in) throws IOException {
        byte[] packet = new byte[24];
        in.readFully(packet);
        return new CameraZoomObservation(ByteBuffer.wrap(packet).order(ByteOrder.LITTLE_ENDIAN));
    }
}
