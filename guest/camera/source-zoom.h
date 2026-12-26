// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <math.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

// Crop before filling Fig's output pools so preview, recording and stills share
// source zoom. NV12's CbCr pairs require even crop dimensions and origins.
struct CameraSourceCrop { size_t left, top, width, height; };

static inline bool camera_source_zoom_valid(double zoom) {
  return isfinite(zoom) && zoom >= 1.0 && zoom <= 16.0;
}

static inline struct CameraSourceCrop camera_source_crop(size_t width, size_t height,
                                                         size_t dstWidth, size_t dstHeight,
                                                         double zoom) {
  struct CameraSourceCrop crop = {0};
  if (width < 2 || height < 2 || width > 4096 || height > 4096 ||
      !dstWidth || !dstHeight || dstWidth > 4096 || dstHeight > 4096 ||
      !camera_source_zoom_valid(zoom)) return crop;
  size_t w = width, h = height;
  if ((uint64_t)width * dstHeight > (uint64_t)height * dstWidth)
    w = height * dstWidth / dstHeight;
  else if ((uint64_t)width * dstHeight < (uint64_t)height * dstWidth)
    h = width * dstHeight / dstWidth;
  crop.width = (size_t)(w / zoom) & ~(size_t)1;
  crop.height = (size_t)(h / zoom) & ~(size_t)1;
  if (crop.width < 2) crop.width = 2;
  if (crop.height < 2) crop.height = 2;
  crop.left = ((width - crop.width) / 2) & ~(size_t)1;
  crop.top = ((height - crop.height) / 2) & ~(size_t)1;
  return crop;
}
