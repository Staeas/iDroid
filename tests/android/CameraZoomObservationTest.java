// SPDX-License-Identifier: GPL-3.0-or-later
package dev.idroid.panel;

import java.io.ByteArrayInputStream;
import java.io.DataInputStream;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;

public final class CameraZoomObservationTest {
    private static byte[] packet(float ui, float total, float width, float height) {
        return ByteBuffer.allocate(24).order(ByteOrder.LITTLE_ENDIAN)
                .putInt(CameraZoomObservation.MAGIC).putInt(7)
                .putFloat(ui).putFloat(total).putFloat(width).putFloat(height).array();
    }

    private static CameraZoomObservation read(byte[] packet) throws IOException {
        // Simulate a stream that splits every packet across single-byte reads.
        return CameraZoomObservation.read(new DataInputStream(new ByteArrayInputStream(packet) {
            @Override public synchronized int read(byte[] b, int off, int len) {
                return super.read(b, off, Math.min(1, len));
            }
        }));
    }

    private static void reject(byte[] packet) throws IOException {
        try { read(packet); }
        catch (IOException expected) { return; }
        throw new AssertionError("invalid zoom observation accepted");
    }

    public static void main(String[] args) throws IOException {
        CameraZoomObservation v = read(packet(5, 5, 0.2f, 0.2f));
        if (v.sequence != 7 || v.ui != 5 || v.total != 5 || v.width != 0.2f || v.height != 0.2f)
            throw new AssertionError("zoom geometry changed in transport");
        v = read(packet(0.5f, 1, 1, 1));
        if (v.ui != 0.5f || v.total != 1) throw new AssertionError("UI and source zoom conflated");
        reject(packet(Float.NaN, 1, 1, 1));
        reject(packet(1, Float.POSITIVE_INFINITY, 1, 1));
        reject(packet(-1, 1, 1, 1));
        reject(packet(1, 1, 0, 1));
        byte[] wrong = packet(1, 1, 1, 1);
        wrong[0] = 0;
        reject(wrong);
        reject(new byte[23]);
        System.out.println("CameraZoomObservationTest: passed");
    }
}
