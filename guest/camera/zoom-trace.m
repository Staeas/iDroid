// SPDX-License-Identifier: GPL-3.0-or-later
// Observe the capture graph above the ISP boundary without replacing its controls.
#import <Foundation/Foundation.h>
#import <CoreMedia/CoreMedia.h>
#import <CoreVideo/CoreVideo.h>
#import <CoreGraphics/CGGeometry.h>
#import <objc/runtime.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <fcntl.h>
#include <math.h>
#include <sys/socket.h>
#include <unistd.h>

static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static FILE *logFile;
static bool attempted;
static unsigned lines, samples;
static double lastTime;
static double requestedSourceZoom, appliedSourceZoom;
static unsigned sourceControlCalls[3]; // supported-property queries, reads, writes

void IDroidCameraTraceSourceControl(unsigned operation) {
  if (operation < 3)
    __atomic_fetch_add(&sourceControlCalls[operation], 1, __ATOMIC_RELAXED);
}

// Observation only: do not make the capture thread wait for logging.
void IDroidCameraTraceSourceZoom(double requested, double applied) {
  if (pthread_mutex_trylock(&lock)) return;
  requestedSourceZoom = requested;
  appliedSourceZoom = applied;
  pthread_mutex_unlock(&lock);
}

static bool relevant(NSString *key) {
  return [key rangeOfString:@"zoom" options:NSCaseInsensitiveSearch].location != NSNotFound ||
         [key rangeOfString:@"crop" options:NSCaseInsensitiveSearch].location != NSNotFound ||
         [key rangeOfString:@"fieldofview" options:NSCaseInsensitiveSearch].location != NSNotFound;
}

// Print scalar geometry only, never frame contents or unrelated attachment values.
static void geometry(id value, NSString *path, unsigned depth, bool selected) {
  if (!value || depth > 4 || lines >= 2048) return;
  if ([value isKindOfClass:NSDictionary.class]) {
    for (id key in value) {
      if (![key isKindOfClass:NSString.class]) continue;
      geometry(value[key], [path stringByAppendingFormat:@"/%@", key], depth + 1,
               selected || relevant(key));
    }
  } else if ([value isKindOfClass:NSArray.class]) {
    unsigned index = 0;
    for (id item in value) {
      if (index >= 16) break;
      geometry(item, [path stringByAppendingFormat:@"/%u", index++], depth + 1, selected);
    }
  } else if (selected && [value isKindOfClass:NSNumber.class]) {
    fprintf(logFile, "geometry %s = %.9g\n", path.UTF8String, [value doubleValue]);
    ++lines;
  } else if (selected && [value isKindOfClass:NSValue.class]) {
    const char *type = [value objCType];
    if (!strcmp(type, @encode(CGRect)) || !strcmp(type, @encode(CGSize)) ||
        !strcmp(type, @encode(CGPoint))) {
      fprintf(logFile, "geometry %s = %s\n", path.UTF8String, [[value description] UTF8String]);
      ++lines;
    }
  }
}

// Mode 10 is observation-only. The serial worker owns its descriptor, and at most
// one small packet is queued per sampled frame; camera preview never waits on IO.
static void observeZoom(CMSampleBufferRef sample, unsigned sequence) {
  CFTypeRef ui = CMGetAttachment(sample, CFSTR("UIZoomFactor"), NULL);
  CFTypeRef total = CMGetAttachment(sample, CFSTR("TotalZoomFactor"), NULL);
  if (!ui || !total || CFGetTypeID(ui) != CFNumberGetTypeID() ||
      CFGetTypeID(total) != CFNumberGetTypeID()) return;
  struct { uint32_t magic, sequence; float ui, total, width, height; } packet =
      {0x315A4D49, sequence, 1, 1, 1, 1};
  _Static_assert(sizeof(packet) == 24, "zoom wire layout");
  CFNumberGetValue(ui, kCFNumberFloatType, &packet.ui);
  CFNumberGetValue(total, kCFNumberFloatType, &packet.total);
  NSDictionary *metadata = (id)CMGetAttachment(sample, CFSTR("MetadataDictionary"), NULL);
  if ([metadata isKindOfClass:NSDictionary.class]) {
    NSDictionary *crop = metadata[@"FinalCropRectFromSource"];
    if ([crop isKindOfClass:NSDictionary.class]) {
      NSNumber *w = crop[@"Width"], *h = crop[@"Height"];
      if ([w isKindOfClass:NSNumber.class]) packet.width = w.floatValue;
      if ([h isKindOfClass:NSNumber.class]) packet.height = h.floatValue;
    }
  }
  if (!isfinite(packet.ui) || packet.ui <= 0 || !isfinite(packet.total) || packet.total <= 0) return;
  static dispatch_once_t once;
  static dispatch_queue_t queue;
  dispatch_once(&once, ^{ queue = dispatch_queue_create("mate-camera-zoom", DISPATCH_QUEUE_SERIAL); });
  dispatch_async(queue, ^{
    static int fd = -1;
    if (fd < 0) {
      fd = open("/dev/idroid-camera-zoom", O_RDWR | O_CLOEXEC);
      if (fd >= 0) {
        int one = 1;
        setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &one, sizeof(one));
      }
    }
    if (fd >= 0 && send(fd, &packet, sizeof(packet), MSG_DONTWAIT) != sizeof(packet)) {
      close(fd);
      fd = -1;
    }
    if (sequence == 120 && fd >= 0) { close(fd); fd = -1; }
  });
}

static void inventory(void) {
  unsigned count = 0;
  Class *classes = objc_copyClassList(&count);
  for (unsigned i = 0; classes && i < count && lines < 192; ++i) {
    const char *name = class_getName(classes[i]);
    if (strncmp(name, "BW", 2)) continue;
    // Prioritize stream/session controls; unrelated inference and analytics classes
    // exhausted the v1 inventory before capture-device controls could be listed.
    if (strstr(name, "Inference") || strstr(name, "Analytics") || strstr(name, "Configuration") ||
        strstr(name, "Metadata") || strstr(name, "Descriptor") || strstr(name, "Encoder")) continue;
    unsigned n = 0;
    Method *methods = class_copyMethodList(classes[i], &n);
    for (unsigned j = 0; methods && j < n && lines < 192; ++j) {
      const char *selector = sel_getName(method_getName(methods[j]));
      if (!relevant([NSString stringWithUTF8String:selector])) continue;
      fprintf(logFile, "interface %s %s %s\n", name, selector, method_getTypeEncoding(methods[j]));
      ++lines;
    }
    free(methods);
  }
  free(classes);
}

// The preview sink already runs after the guest's crop/scale nodes. Sample at 2 Hz,
// at most 120 times per camera-service lifetime; never block waiting for the trace lock.
void IDroidCameraTraceSample(CMSampleBufferRef sample) {
  if (!sample || pthread_mutex_trylock(&lock)) return;
  if (attempted && !logFile) {
    pthread_mutex_unlock(&lock);
    return;
  }
  @autoreleasepool {
    if (!attempted) {
      attempted = true;
      logFile = fopen("/var/mobile/Media/mate-camera-zoom.log", "w");
      if (logFile) {
        fputs("Mate camera graph trace v3 (source zoom)\n", logFile);
        inventory();
      }
    }
    struct timespec now;
    clock_gettime(CLOCK_MONOTONIC, &now);
    double seconds = now.tv_sec + now.tv_nsec / 1e9;
    if (logFile && samples < 120 && lines < 2048 && seconds - lastTime >= 0.5) {
      lastTime = seconds;
      ++samples;
      observeZoom(sample, samples);
      fprintf(logFile, "source requested %.6f applied %.6f\n", requestedSourceZoom, appliedSourceZoom);
      ++lines;
      fprintf(logFile, "source controls support=%u read=%u write=%u\n",
              __atomic_load_n(&sourceControlCalls[0], __ATOMIC_RELAXED),
              __atomic_load_n(&sourceControlCalls[1], __ATOMIC_RELAXED),
              __atomic_load_n(&sourceControlCalls[2], __ATOMIC_RELAXED));
      ++lines;
      CVPixelBufferRef image = CMSampleBufferGetImageBuffer(sample);
      fprintf(logFile, "sample %u pts %.6f image %zu %zu\n", samples,
              CMTimeGetSeconds(CMSampleBufferGetPresentationTimeStamp(sample)),
              image ? CVPixelBufferGetWidth(image) : 0, image ? CVPixelBufferGetHeight(image) : 0);
      ++lines;
      for (int mode = 0; mode < 2; ++mode) {
        CFDictionaryRef attachments = CMCopyDictionaryOfAttachments(NULL, sample, mode);
        geometry((id)attachments, @"sample", 0, false);
        if (attachments) CFRelease(attachments);
        attachments = image ? CVBufferCopyAttachments(image, mode) : NULL;
        geometry((id)attachments, @"image", 0, false);
        if (attachments) CFRelease(attachments);
      }
      geometry((id)CMSampleBufferGetSampleAttachmentsArray(sample, false), @"per-sample", 0, false);
      fflush(logFile);
    }
    if (logFile && (samples >= 120 || lines >= 2048)) {
      fclose(logFile);
      logFile = NULL;
    }
  }
  pthread_mutex_unlock(&lock);
}
