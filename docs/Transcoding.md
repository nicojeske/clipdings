# Transcoding and HDR

When enabled, Clipdings will create lower quality versions of your original supported file type videos. Your viewers can then choose to play your videos at lower qualities that their internet can handle. Clipdings will also attempt to automatically downgrade the quality of a viewer who is constantly buffering.

Transcoding is off by default. To enable it, set the following environment variables:

```
ENABLE_TRANSCODING=true
TRANSCODE_GPU=true   # optional, NVIDIA only
```

CPU transcoding works out of the box. For NVIDIA GPU transcoding you need three things: an NVIDIA GPU with NVENC support, the NVIDIA driver and [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html) installed on the host, and the container started with GPU access (`--gpus all` or `runtime: nvidia`).

The published `-lite` images transcode on the CPU only. For NVIDIA, build the full image from `Dockerfile` (`docker build -t clipdings .`).

The image ships with `NVIDIA_DRIVER_CAPABILITIES=compute,utility,video`, which is what makes the NVIDIA Container Toolkit mount the NVENC libraries into the container. You do not need to set it yourself. If you do override it, it must include `video` (or be `all`), otherwise `nvidia-smi` will work inside the container but ffmpeg will have no NVENC encoder and Clipdings will fall back to CPU transcoding.

**GPU requirements:** NVIDIA GPU with NVENC support.

## Docker / Docker Compose Setup

1. Install the NVIDIA driver and NVIDIA Container Toolkit on the host.
2. In `docker-compose.yml`, uncomment either `runtime: nvidia` or the `deploy.resources.reservations.devices` block (or pass `--gpus all` to `docker run`).
3. Set:
   ```
   ENABLE_TRANSCODING=true
   TRANSCODE_GPU=true
   ```

## Unraid Setup

1. Install the "NVIDIA Driver" plugin from Apps / Community Applications.
2. Add to the Clipdings container environment:
   ```
   ENABLE_TRANSCODING=true
   TRANSCODE_GPU=true
   NVIDIA_DRIVER_CAPABILITIES=all
   ```
   `NVIDIA_DRIVER_CAPABILITIES` is optional on current images, which already default to `compute,utility,video`. It is required on older images, and harmless to keep.
3. Add `--gpus=all` to "Extra Parameters".

## Encoder Selection

Clipdings automatically selects the best available encoder.

**GPU mode** (`TRANSCODE_GPU=true`):

| Encoder            | Requirement                |
| ------------------ | -------------------------- |
| AV1 (av1_nvenc)    | RTX 40 series or newer     |
| H.264 (h264_nvenc) | GTX 1050 or newer          |
| CPU fallback       | Used if GPU encoding fails |

**CPU mode** (`TRANSCODE_GPU=false`):

| Encoder | Notes                            |
| ------- | -------------------------------- |
| H.264   | Most compatible, faster encoding |
| AV1     | Best compression, slower         |

## HDR Videos

HDR captures (10-bit BT.2020 with the PQ or HLG transfer, as NVIDIA and console recorders produce) play back flat and washed out in most browsers, and plain transcodes inherit the problem. Clipdings flags these videos and can make a tone-mapped SDR copy at the source resolution, which then plays as the **Source** quality and is what the lower qualities are made from. The original file is never modified, and the copy can be removed again from the video's editor.

Open an HDR video, choose **Edit**, and use the **Dynamic Range** row: pick an operator and apply it, or **Compare** the operators side by side on a few random frames of the video before choosing. Under Settings → Transcoding you can set the default operator and turn on automatic conversion of every HDR video (`transcoding.tonemap_default` and `transcoding.auto_tonemap` in `config.json`).

| Operator | Needs                                  | Notes                                                  |
| -------- | -------------------------------------- | ------------------------------------------------------ |
| bt.2390  | ffmpeg with libplacebo + a Vulkan device | The broadcast standard. Even-handed and faithful. On the GPU with the NVIDIA runtime, otherwise through Mesa's software Vulkan, which is slow |
| spline   | ffmpeg with libplacebo + a Vulkan device | libplacebo's own curve; keeps contrast and punch        |
| bt.2446a | ffmpeg with libplacebo + a Vulkan device | The other broadcast standard; brighter and more vivid   |
| hable    | ffmpeg with libzimg (zscale), or libplacebo + GPU | Default on CPU, darker and more contrasty      |
| mobius   | ffmpeg with libzimg (zscale), or libplacebo + GPU | Lighter than hable                             |
| reinhard | ffmpeg with libzimg (zscale), or libplacebo + GPU | Lightest                                       |

`Auto` picks bt.2390 when libplacebo can run on a GPU and hable otherwise. When a GPU is available every operator runs on it through libplacebo; without one, hable, mobius and reinhard run on the CPU. Each operator shows a GPU or CPU badge where it is chosen. Operators the server's ffmpeg cannot run are greyed out. Both images ship every operator; for bt.2390 to use the GPU the container needs `graphics` in `NVIDIA_DRIVER_CAPABILITIES`, which the full image sets by default.
