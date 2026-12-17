# RPCS3 collector

Run only against the [private R6 build](../build/README.md) and its pinned R4 dependencies. The private server has a dedicated run directory, offline Docker image, known firmware, Demo Disc and two advisory locks for slot 7 and recorder 0. The launcher checks these inputs before starting. It exposes no host display, microphone, audio device, physical input or external network to the guest.

## Prepare

From the PS3 repository with an exclusive, verified Sweet Storage lease in `HELWORKS_SWEET_TEMP`, run `py -3.11 -B tools/harness/runtime/package.py`. It prints a tar path, its SHA-256 and the digest of the file manifest. Keep the last digest outside the archive. Transfer only the reviewed tar to the private server, verify its digest, then unpack it into a fresh owner-only `tools-*` directory under the server's PS3 run root. This directory must contain just the 15 sources and their manifest.

The R6e archive has SHA-256 `5069f479dff1a1794627a57833e24f1c02cec4250734d65a2df797a6afa69dcf`. For this exact archive, the following example expects a fresh private output name and the already verified tool directory.

~~~bash
cd /mnt/media_8tb_1/helworks-runs/ps3-harness
pin=9d2ce3f74b6a63d688d8407538dd9f798ac1f91d7d5f506f04bd7976b5b44809
bash tools-r6e/runtime/launch.sh pause ps3-pause-example "$pin"
~~~

## Modes and retention

- `census` checks the page map at four boundaries. `surface` also records a diagnostic video.
- `pause` collects 24 full samples during one launch. `frames` takes 49 samples during four launches on a single continuous recording.
- Both proof modes compile LLVM in a separate warmup and require confirmed termination before opening the recorder. Only the in-memory compilation cache is reused. Every measured launch has its own MCP process, guest profile, journal and clock trace. The capture spans all measured launches including their first instructions.
- Guest memory and video stay in a private tmpfs during collection. Docker memory limits are 16 GiB or 24 GiB for Frames. The result directory receives a compressed, checksummed evidence archive after the timed run. Extract it only in private storage. Logs, snapshots, firmware and native caches must stay out of the public site.

An archive or a successful process exit alone does not qualify a proof. Apply the [Pause](../pause/README.md) or [Frames](../frames/README.md) review to the exact run. Reject any failed launch, missing sample, unstable frozen state, missed video deadline or mismatch in a compared generation.
