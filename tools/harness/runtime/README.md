# RPCS3 collector

Run only against the [private R7 build](../build/R7.md) and its pinned R4 dependencies. The private server has a dedicated run directory, offline Docker image, known firmware, Demo Disc and two advisory locks for slot 7 and recorder 0. The launcher checks these inputs before starting. It exposes no host display, microphone, audio device, physical input or external network to the guest.

## Prepare

From the PS3 repository with an exclusive, verified Sweet Storage lease in `HELWORKS_SWEET_TEMP`, run `py -3.11 -B tools/harness/runtime/package.py`. It prints a tar path, its SHA-256 and the digest of the file manifest. Keep the last digest outside the archive. Transfer only the reviewed tar to the private server, verify its digest, then unpack it into a fresh owner-only `tools-*` directory under the server's PS3 run root. This directory must contain just the 31 inputs and their manifest.

The R7 archive with the size-only RPCS3 region reader has SHA-256 `0cb6173f9e995ac59d5867070e5a224f994369817a6d244c0c359d6f914e8a0e`. For this exact archive, the following example expects a fresh private output name and the already verified tool directory.

~~~bash
cd /mnt/media_8tb_1/helworks-runs/ps3-harness
pin=55e1c6214be5fc4218859c12c2d4566e09185684f70198726592d9168845d6a8
bash tools-55e1c6214be5/runtime/launch.sh suite ps3-suite-example "$pin"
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

### Private archive replay

The first R7 suite used collector manifest `353bf9a4fc70ec4492fafb0d99992cf73fb4c6837bf3ae737a1c1e3d0d56dfbb`. Its Pause sample at F516 already contained an Update for the following flip. Keep that run rejected. The historical Frames reader also required address and length, while the pinned producer advertises zero-based windows by size. The new reader checks the exact wire fields and sizes before passing the declaration to the historical checker. The raw journal and all recorded addresses remain unchanged.

Set `HELWORKS_SSH_TARGET` to the private storage host pinned in `relay.py`. Use the exporter in each feature directory with its policy above and `--server-archive-sha256` from this table. The build pass needs a new empty private input directory and an absent output directory. Review replays the same archive from scratch and compares every transferred byte, re-encodes the clips and repeats site validation. Raw memory, block reads and the transport journal stay on the storage host.

| Command | Preserved input | SHA-256 |
| --- | --- | --- |
| `frames/proof.py` | `ps3-r7-suite-a/frames.tar.gz` | `055f66cc590b03188e14652fc708b3b0ac374e4c945898a5c7816d2317c73044` |
| `pause/publish.py` | `ps3-r7-pause-b/pause.tar.gz` | `0767f09d921cbe62051bf0704593c949e55a19c2e5abcd2479071c017e99b520` |
