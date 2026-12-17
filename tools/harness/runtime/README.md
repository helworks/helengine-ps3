# RPCS3 collector

Run only against the [private R7 build](../build/R7.md) and its pinned R4 dependencies. The private server has a dedicated run directory, offline Docker image, known firmware, Demo Disc and two advisory locks for slot 7 and recorder 0. The launcher checks these inputs before starting. It exposes no host display, microphone, audio device, physical input or external network to the guest.

## Prepare

From the PS3 repository with an exclusive, verified Sweet Storage lease in `HELWORKS_SWEET_TEMP`, run `py -3.11 -B tools/harness/runtime/package.py`. It prints a tar path, its SHA-256 and the digest of the file manifest. Keep the last digest outside the archive. Transfer only the reviewed tar to the private server, verify its digest, then unpack it into a fresh owner-only `tools-*` directory under the server's PS3 run root. This directory must contain just the 31 inputs and their manifest.

The R7 archive has SHA-256 `eab98a27e96e8efeee3ee4f578a53d04ed06a8b451bb608a24ba6c3a4ff86aa0`. For this exact archive, the following example expects a fresh private output name and the already verified tool directory.

~~~bash
cd /mnt/media_8tb_1/helworks-runs/ps3-harness
pin=353bf9a4fc70ec4492fafb0d99992cf73fb4c6837bf3ae737a1c1e3d0d56dfbb
bash tools-353bf9a4fc70/runtime/launch.sh suite ps3-suite-example "$pin"
~~~

## Modes and retention

- `census` checks the page map at four boundaries. `surface` also records a diagnostic video.
- `pause` collects 24 full samples during one launch. `frames` takes 49 samples during four launches on a single continuous recording.
- `suite` runs Pause and Frames in order with separate recordings and archives. The second stage reuses only the first stage's ephemeral LLVM cache. Each archive is sealed before the offline verifier runs. A nonzero exit during review leaves the original evidence intact.
- Both standalone proof modes compile LLVM in a separate warmup and require confirmed termination before opening the recorder. Only the in-memory compilation cache is reused. Every measured launch has its own MCP process, guest profile, journal and clock trace. The capture spans all measured launches including their first instructions.
- Guest memory and video stay in a private tmpfs during collection. Docker memory limits are 16 GiB for Pause, 24 GiB for Frames and 31 GiB for the suite. The result directory receives a compressed, checksummed evidence archive after the timed run. Extract it only in private storage. Logs, snapshots, firmware and native caches must stay out of the public site.

An archive or a successful process exit alone does not qualify a proof. Apply the [Pause](../pause/README.md) or [Frames](../frames/README.md) review to the exact run. Reject any failed launch, missing sample, unstable frozen state, missed video deadline or mismatch in a compared generation.


## Audit

The pinned policies have SHA-256 `2a2b8bfde289f66bfb3d6dd5a6b7f57f86310079aecd9e33ce5c9dd508cd087f` for Pause and `02345eb79f66587b85e3b246dcf6f5e978fcc1e19977ac86c17de1d85aa8beee` for Frames. The offline server check reconstructs private machine state, decodes the full recording and inspects its timing. Publication additionally requires the clip checks and the separate website validators.

The collector package uses the historical `free_review.py` and `scope.py` sources in the sibling `docs/codex/platform-resume/ps3-pause` directory. Preserve this workspace layout when rebuilding the private package.
