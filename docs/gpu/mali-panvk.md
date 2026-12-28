# ARM Mali Bifrost/Valhall support via Mesa PanVK (`mali_kbase`)

Unrooted Vulkan hardware acceleration for ARM Mali Bifrost and Valhall GPUs
(such as **MediaTek Helio G99 / G100 / Mali-G57 MC2**) whose vendor Vulkan driver
is below `metal2vulkan-runtime`'s Vulkan 1.3 floor (e.g. Vulkan 1.1.177), or where
the user chooses PanVK over a working vendor driver.

## How it works

1. **Selectable Mesa PanVK (`libvulkan_panfrost.so`) via `libadrenotools`:**
   A package that carries the driver offers **PanVK** in Settings → Display and graphics →
   GPU Driver. **Auto** detects Mali's kbase (`/dev/mali0` or `/dev/mali`) and, on a first
   boot or after the package, system or driver mode changes, tries the device's own driver first: a usable
   system driver keeps drawing, and PanVK is selected only as its fallback (or when the user
   chooses PanVK explicitly). As with other drivers, the driver and reduced mode that last
   took the device are remembered for the same package, system and driver mode. The driver runs with
   `PAN_I_WANT_A_BROKEN_VULKAN_DRIVER=1` and, at the small floor, `M2V_SMALL_FLOOR=1`
   (512-thread compute workgroups and optional `shaderOutputLayer`;
   `shaderOutputViewportIndex` is already optional in `metal2vulkan`'s floor). When PanVK
   precedes the system driver in the attempt order (explicit PanVK, or a remembered PanVK
   winner), its small-floor attempt runs before the system driver's small-floor and
   adapter fallbacks, so a Mali-G78 refused at the normal floor for lacking
   `shaderOutputLayer` and offering 512-thread instead of 1024-thread compute workgroups
   still gets its full-GPU attempt. Explicit System and fresh Auto selections keep the
   existing fallback order, with the phone adapter ahead of PanVK's small floor. Tested
   with
   `JimVulkan/mali-panvk` `mali-panvk-27.0.0-devel-r10` (Mesa 27 over stock `/dev/mali0`
   `mali_kbase`); the package builds `mali-panvk-27.0.0-devel-r11` (Mesa 27.0.0-devel-f434375),
   pinned in `gpu/sources.lock`.
2. **Driver identity check and extension filtering (`gpu/host/vulkan_shim.c`):**
   When `IDROID_VULKAN_DRIVER_NAME=libvulkan_panfrost.so`, `vulkan_shim.c` verifies
   `VkPhysicalDeviceDriverProperties::driverID == VK_DRIVER_ID_MESA_PANVK` in `vkCreateDevice`
   so a silent `libadrenotools` fallback to the vendor driver cannot enter the phone's
   small-floor PanVK path. It also hides device extensions a driver advertises but cannot
   honor. The attachment feedback loop extensions
   (`VK_EXT_attachment_feedback_loop_layout` and
   `VK_EXT_attachment_feedback_loop_dynamic_state`) are hidden by default for PanVK
   (`IDROID_VULKAN_HIDE_FEEDBACK_LOOP=0` keeps them; `=1` hides them for any driver), plus any
   comma-separated names in `IDROID_VULKAN_HIDE_EXTENSIONS`. Enabled defaults take the first
   table entries so a long custom list cannot drop them; custom names fill the rest. Setting
   either override explicitly makes `gpu-host` load the shim for a system-driver attempt too,
   without `--driver` or `--adapt`.
   PanVK 27.0.0-devel-r10 on Mali-G715 advertises both feedback-loop extensions, while
   metal2vulkan's feedback-loop render path is not part of the validated PanVK path; hiding
   them selects the render-pass/subpass fallback documented under "In-place attachment reads"
   in `gpu/README.md`. This is a conservative workaround rather than a conformance claim:
   re-test future PanVK releases with `IDROID_VULKAN_HIDE_FEEDBACK_LOOP=0`.
3. **Zero-copy MediaTek `AHardwareBuffer` display (`gpu/host/display_out.hpp`):**
   When running on PanVK, `DisplayOut` allocates linear uncompressed `AImageReader` buffers
   (`GPU_FRAMEBUFFER | GPU_SAMPLED_IMAGE | CPU_READ_OFTEN`, without `COMPOSER_OVERLAY`) and
   waits on PanVK's acquire fence (`poll` with `EINTR` retry; timed-out frames are returned
   via `AImage_deleteAsync` without publishing) before handing the buffer to the app,
   avoiding black frames on MediaTek SurfaceFlinger while keeping hardware AFBC enabled on
   internal offscreen render targets.
   PanVK stays with the image reader where other drivers present the library's own buffers
   (`DisplayOut::presents_ring`): there the wait would hold the window's render thread, which
   nearly halved the Home Screen's frame rate on a Mali-G610. To test a newer PanVK with the
   ring, put `--env` and `IDROID_PRESENT_RING=1` in `files/gpu-host.args`, a line each; `0`
   gives any other driver the image reader.
4. **Runtime tuning (`app/src/dev/idroid/panel/Gpu.java`):**
   - Keeps refresh rate at 60 Hz only when running under `M2V_SMALL_FLOOR=1` (e.g. 2-core
     Mali-G57); GPUs that pass the standard floor keep native high refresh rates (e.g. 120 Hz).
   - Enables Mesa's size-bounded disk shader cache (`MESA_SHADER_CACHE_DIR`, 512 MiB) and
     async submit thread (`MESA_VK_ENABLE_SUBMIT_THREAD=1`).
5. **Present wait ceiling (`gpu/host/gpu-host.cpp`):**
   PanVK submits in bursts, so a frame's picture can arrive after the default 50 ms wait. The
   host uses a 250 ms ceiling when `IDROID_VULKAN_DRIVER_NAME=libvulkan_panfrost.so`; other
   drivers keep 50 ms. The value gives a burst headroom while bounding stale-present latency
   (and is keyed on the driver rather than the GPU model); `--present-wait-ms MS` (or
   `IDROID_PRESENT_WAIT_MS`) overrides either. The test run on MT6985 reached 120 fps with
   zero dropped frames.
6. **Host-memory imports on a Mali that does not snoop (`gpu/patches/metal2vulkan`):**
   PanVK on a Mali whose kbase runs `COHERENCY_NONE` (MediaTek's Mali-G610) offers a host
   pointer only cached, non-coherent memory types. `metal2vulkan-runtime` takes those imports
   as it takes ARM's proprietary driver's: mapped in place and flushed and invalidated by the
   shared memory's coherence tracking. Without it every import of guest memory is refused and
   copied instead.

## Huawei Mate 40 Pro+

On the NOP-AN00 with Kirin 9000 and a Mali-G78 MC24, Huawei's r34p0 driver reports
Vulkan 1.1.191. The adapter still falls short of the runtime's requirements for
`shaderInt64` and `shaderDemoteToHelperInvocation`. Bundled PanVK runs the iOS
compositor on the stock kbase driver at the small floor and a 60 Hz guest cap.
On Huawei build 103.0.0.163C00, Auto tries the verified small-floor PanVK
configuration first when it has no current saved result. This saves four
unsuccessful device probes on a fresh install or an APK update. Other system
builds use the regular probe order. The usual fallbacks remain available.

For this model the default iPhone rendering quality is 2×. At the stock interface
size it draws 780 × 1688 pixels, about 44% of the 1170 × 2532 pixels at 3×.
The 2× setting trades sharpness and the iOS status-bar clock for smoother motion.
An explicit Rendering quality selection takes precedence.

For iPhone boots using PanVK on this model's Android 12 build, the app uses
the direct display link to avoid the extra relay process. The host verifies
the app is its parent before sending frames. Set `IDROID_DISPLAY_DIRECT=0` via
`--env` in `files/gpu-host.args` to use the relay.

In `gpu/perf/app-drag.sh home` runs on the upstream beta at a 60 Hz guest cap,
3× with the relay delivered 16.5–19.5 fps over two runs. Three 2× runs with the
relay delivered 20.7–39.1 fps, and three 2× runs with the direct link delivered
23.7–48.8 fps. Each run returns the frame count received by the app over the
sample window. Android's actual presentation rate varies with the workload.
Forcing 90 Hz had a higher peak and longer gaps in repeated runs. A 320-point
interface at 2× also ran slower across the swipe test. Keep the default
390-point layout and 60 Hz cap for steadier motion on this phone.

The host detects four performance cores on this Kirin and places its frame threads
on CPUs 4–7 through the existing CPU placement policy. This device's Android
power HAL does not provide ADPF hint sessions.

### Fragment reads through graphics pipeline libraries

On the NOP-AN00 / Huawei `103.0.0.163C00`, PanVK reports driver version
`0x06863063` and enables graphics pipeline libraries. With the v0.12.0
runtime, a fragment texture read through this path returns zero texels even
though querying the texture's dimensions and copying its pixels to a CPU buffer
both give correct results. This affects the bundle's own surface-turn shader:
backboardd renders the landscape frame but stores a black portrait scanout.
It also turns an ordinary `444f` still green when the compositor converts the
zero luma and chroma to RGB. The original photograph remains intact.

A standalone guest test used the installed bundle's own turn shader, patterned
64x96 BGRA IOSurfaces, an owned BGRA texture and a neutral `444f` surface read
through `MTLPixelFormatYCBCR8_444_2P` (503). Each of the four turn directions,
the owned texture and the photo conversion had 6,144 incorrect pixels with
graphics pipeline libraries enabled. Keeping the same binaries and driver but
hiding `VK_EXT_graphics_pipeline_library` made all six cases pass with zero
incorrect pixels. The two-subpass attachment-read fix remained enabled.
A direct Vulkan test of the translated fragment shader also read correct pixels;
this evidence isolates the pipeline-library path, rather than a general texture
read or CPU publication failure.

`Gpu.addMatePanvkOptions` therefore hides that optional extension for the existing
verified phone/PanVK profile. metal2vulkan selects its normal monolithic Vulkan
pipelines; Metal, GPU rendering, the direct display link and the two-subpass
Liquid Glass fix remain active. Pipeline compilation may take longer without
fast linking. Other Android builds, device identities and drivers retain their
usual capabilities. User-supplied `gpu-host.args` follow the profile as before.
Retest an updated PanVK/runtime before widening or removing this restriction.

`metalsurf` also checks fragment reads from a padded `444f` surface after two
CPU writes (luma 80 and 160 with neutral chroma). The isolated photo regression
returned 6,144/6,144 wrong pixels at both levels before the extension filter,
and 0/6,144 afterwards. It can be run with the normal guest shader library:

```sh
IDROID_TARGET=app BUNDLE=keep scripts/test-gpu.sh /usr/local/bin/metalsurf
# Add --env IDROID_VULKAN_HIDE_EXTENSIONS=VK_EXT_graphics_pipeline_library
# to HOST_FLAGS to compare the monolithic path on an affected driver.
```

The installed Photos UI and rotation transition still need validation after
installing the APK carrying the new startup profile. These isolated tests do
not replace that final device check.

### Photos CPU write publication

On `259142fd`, a full-size still in Photos was solid green while its thumbnails
were correct. A read-only snapshot found ordinary nonzero luma and neutral chroma
in its 780x1040 `444f` surface's shared RAM; the host's cached GPU surface still
reported CPU generation 0 with no pending GPU writes. The original file and
Photos caches were left intact.

Kernel scaler and JPEG writes previously announced a CPU write before doing it.
A GPU's first import during that interval can cache the old cleared pixels,
without a later generation notifying it of completion. `iosurface::CpuWrite`
now synchronizes destination contents at entry and publishes dirty state and the
unlock seed at scope exit. Scaler, JPEG and software framebuffer writes use that
scope while retaining their surface holds. No driver-specific rendering path or
additional image copy is introduced.

The transfer regression models a GPU cache snapshot at publication. The old
implementation publishes the untouched destination; the new implementation
publishes the completed NV12/P010 crop, including preserved pixels outside it.
This test fails before the change and passes afterwards. Recovery of the actual
Photos display did not recover with this change alone in `0.12.0-47`.
Generation 0 can also be legitimate when the CPU finished writing before the
first GPU registration. The pipeline-library comparison above reproduces the
remaining green display independently of CPU publication timing.

## Building

`JimVulkan/mali-panvk` is pinned as `panvk` in `gpu/sources.lock` and built like Turnip by
`scripts/build-gpu.sh driver`: the shared driver prerequisites and sources are in
[gpu/README.md](../../gpu/README.md), and `libidroid_vulkan.so` and Turnip are built alongside
PanVK. PanVK's host tools (`mesa_clc`, `vtn_bindgen2`, `panfrost_compile`) run with the host's
LLVM, then `libvulkan_panfrost.so` is built for Android arm64 into `build/gpu/driver`,
beside `libvulkan_freedreno.so`, `libidroid_vulkan.so` and libadrenotools' hooks. `build-apk.sh`
packs them all, and the APK workflow fails if `libvulkan_panfrost.so` is missing.

PanVK needs Linux (WSL works), Android NDK r29 or newer, Meson 1.4+, Ninja, Python 3.10+ with
mako, packaging and pyyaml, pkg-config, glslangValidator 12.2+, SPIRV-Tools 2024.1 or newer,
and clang, LLVM, libclc and the SPIR-V LLVM translator of one major version (LLVM 21 was
tested upstream; the APK workflow installs LLVM 20 and SPIRV-Tools 2025.1 from Ubuntu 24.04's
`noble-updates`). Its first configure fetches libdrm, zlib and expat through Meson's wraps, so
it needs network access.

```sh
scripts/gpu-sources.sh libadrenotools mesa panvk
scripts/build-gpu.sh driver
```

`PANVK=FILE` with `PANVK_NOTICES=FILE` still packages a `libvulkan_panfrost.so` built elsewhere
and its notices instead; `build-gpu.sh` refuses to package the driver without the notices.
`PANVK=none` builds Turnip and the shim only (removing a stale `libvulkan_panfrost.so`), for
hosts without PanVK's Linux toolchain; the official APK workflow leaves `PANVK` unset and
fails if `libvulkan_panfrost.so` is missing. The notices from `android/NOTICE.txt`, plus the
copyright notices and license terms collected from the compiled sources into
`build/gpu/driver/LICENSES.txt`, are appended by `build-apk.sh` to the app's `assets/NOTICES.txt`.
