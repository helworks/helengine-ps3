# PS3 gameplay iteration

## Local end-to-end check

After the preparation steps below and the [local runtime setup](../local/README.md), use a fresh run name from the repository root.

~~~powershell
py -3.11 -B tools/harness/iteration/replay.py demo-01
~~~

With both compiler workers and the local MCP open, the check rebuilds A, B and A from C# and then launches A and B as independent controls. Each compilation must match the read-only slot's ELF, debug SELF and cooked assets before that slot can run. The interpreter uses a fresh guest for each launch. The script checks linked PPU instructions at F1 and F260, menu identity at F125, matching PNGs through F159, a changed HUD and image at F193 and F260, and identical repeat observations. Only a complete run gets `verified.json` in `iteration/replay-<name>`. This development check does not use a save state or qualify Code for the public wiki.

The December 16 local run `static-2` took 28.132 s to set up the two workers and private runtime. All values below are seconds. Total includes verification and stop. The two controls use the matched packages without compiling.

| Launch | C# conversion | Edit to debug SELF | Boot to F1 | Total through F260 | Result at tick 99 |
| --- | ---: | ---: | ---: | ---: | ---: |
| A | 0.242 | 1.975 | 9.989 | 21.041 | 298 |
| B | 0.309 | 2.275 | 10.702 | 22.130 | 496 |
| A | 0.108 | 2.266 | 9.440 | 20.490 | 298 |
| A control | — | — | 9.866 | 18.729 | 298 |
| B control | — | — | 9.688 | 18.161 | 496 |

The optional `--decoder llvm` can take minutes on the first boot of a different ELF. An earlier LLVM run failed the third stop acknowledgement and produced no success receipt. The development cache now exposes only files verified against a previous successful session.

## Build preparation

Use the local image and NVIDIA Cg library pinned in toolchain-lock.json. All native compilation, shader generation, import fixups and SELF packaging run in the platform Docker image. The container runs offline, uses a read-only root and mounts the verified Cg library read-only. Reserve a private Sweet Storage directory with request_folder, verify it with get_lease and set HELWORKS_SWEET_TEMP, TEMP, TMP and TMPDIR to that directory.

After staging the CLI pair with the prepare harness, run these commands from the PS3 repository root.

~~~powershell
py -3.11 -B tools/harness/iteration/ps3_native.py --prepare A B
py -3.11 -B tools/harness/disc/test_ps3_package.py
py -3.11 -B tools/harness/iteration/ps3_native.py --managed --incremental A B A
~~~

The sibling builds/helengine-ps3/ps3/harness/iteration directory holds the fixed kit, native/00 for A, native/01 for B and numbered managed results. The package follows the Core player's loose directory layout. The executable directory must expose USRDIR/content through /app_home. No ISO conversion is required.

The fixed kit compiles the platform with the player's Core definitions and stores the engine, generated extras and shader objects. The worker reads the unity include order and assembles two separate translation units without changing generated files. It recompiles the gameplay module and its component deserializer on each request. Fixed generated sources use -O2 and mutable gameplay uses -O0 with a precompiled header. Native platform files keep -O2. Debug symbols for source lines are disabled, while the linked PPU ELF retains the symbol table. Rebuild the kit when any fixed inputs change.

~~~python
with ps3_native.Compiler(incremental=True) as worker:
    folder = worker.build(index, emitted)
    executable = folder / ps3_native.FAKE
    symbols = folder / ps3_native.ELF
~~~

Pass the two emitted cpp/hpp pairs in a directory. Consume the result before the next request reuses that slot. Keep the gameplay interface stable. Full builds include the normal SELF and link map. The rom_only option omits the map. Incremental mode omits both the map and the normal SELF. All modes preserve the SDK's strip, sprxlinker and fself sequence for debug deployment. Use only the products recorded in the current receipt.

The SDK's normal SELF can vary between identical compilations. Managed validation compares the ELF and debug SELF byte for byte with the native references and records a separate digest for each normal SELF. Run `tools/harness/disc/ps3_package.py` with one or more result directories to check SELF program headers, the debug SELF code section, retained product digests and all content files. It does not verify encrypted payload contents or run an emulator.
