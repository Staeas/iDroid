// SPDX-License-Identifier: GPL-3.0-or-later
#include "../../guest/camera/source-zoom.h"
#include <assert.h>
#include <stdio.h>

int main(void) {
  struct CameraSourceCrop photo = camera_source_crop(3264, 2448, 3264, 2448, 1);
  assert(photo.left == 0 && photo.top == 0 && photo.width == 3264 && photo.height == 2448);
  struct CameraSourceCrop preview = camera_source_crop(1920, 1080, 3264, 2448, 1);
  assert(preview.left == 240 && preview.top == 0 && preview.width == 1440 && preview.height == 1080);
  struct CameraSourceCrop zoom = camera_source_crop(1920, 1080, 3264, 2448, 5);
  assert(zoom.left == 816 && zoom.top == 432 && zoom.width == 288 && zoom.height == 216);
  struct CameraSourceCrop landscape = camera_source_crop(3264, 2448, 1920, 1080, 1);
  assert(landscape.left == 0 && landscape.top == 306 && landscape.width == 3264 && landscape.height == 1836);
  struct CameraSourceRect unzoomed = camera_source_rect(1920, 1080, 3264, 2448, 1);
  assert(unzoomed.x == 0 && unzoomed.y == 0 && unzoomed.width == 1 && unzoomed.height == 1);
  struct CameraSourceRect two = camera_source_rect(3264, 2448, 3264, 2448, 2);
  assert(two.x == 0.25 && two.y == 0.25 && two.width == 0.5 && two.height == 0.5);
  // Preview and still inputs have different dimensions. In both, reconstructing
  // the crop from frame metadata must land on the NV12 pixels actually emitted.
  const size_t inputs[][2] = {{1920, 1080}, {3264, 2448}};
  for (size_t j = 0; j < sizeof(inputs) / sizeof(inputs[0]); ++j) {
    size_t width = inputs[j][0], height = inputs[j][1];
    struct CameraSourceCrop base = camera_source_crop(width, height, 3264, 2448, 1);
    for (unsigned i = 100; i <= 1600; ++i) {
      double factor = i / 100.0;
      struct CameraSourceCrop c = camera_source_crop(width, height, 3264, 2448, factor);
      struct CameraSourceRect r = camera_source_rect(width, height, 3264, 2448, factor);
      assert(r.x >= 0 && r.y >= 0 && r.width > 0 && r.height > 0);
      assert(r.x + r.width <= 1 && r.y + r.height <= 1);
      assert(fabs(base.left + r.x * base.width - c.left) < 1e-8);
      assert(fabs(base.top + r.y * base.height - c.top) < 1e-8);
      assert(fabs(r.width * base.width - c.width) < 1e-8);
      assert(fabs(r.height * base.height - c.height) < 1e-8);
    }
  }
  // Every supported factor must stay centered, in bounds and aligned across
  // luma/chroma. Rounding can lose less than two source pixels on either axis.
  for (unsigned i = 100; i <= 1600; ++i) {
    double factor = i / 100.0;
    struct CameraSourceCrop c = camera_source_crop(3264, 2448, 1920, 1080, factor);
    assert(!((c.left | c.top | c.width | c.height) & 1));
    assert(c.width >= 2 && c.height >= 2);
    assert(c.left + c.width <= 3264 && c.top + c.height <= 2448);
    assert(fabs(2.0 * c.left + c.width - 3264) <= 2);
    assert(fabs(2.0 * c.top + c.height - 2448) <= 2);
    assert(fabs(c.width - 3264 / factor) < 2);
    assert(fabs(c.height - 1836 / factor) < 2);
  }
  for (unsigned i = 0; i < 6; ++i) {
    const double invalid[] = {0, -1, 0.5, 16.01, INFINITY, NAN};
    assert(!camera_source_zoom_valid(invalid[i]));
    assert(camera_source_crop(1920, 1080, 3264, 2448, invalid[i]).width == 0);
    assert(camera_source_rect(1920, 1080, 3264, 2448, invalid[i]).width == 0);
  }
  assert(camera_source_crop(0, 1080, 3264, 2448, 1).width == 0);
  assert(camera_source_crop(1920, 1080, 0, 2448, 1).width == 0);
  assert(camera_source_crop(8192, 1080, 3264, 2448, 1).width == 0);
  puts("camera source zoom geometry OK");
}
