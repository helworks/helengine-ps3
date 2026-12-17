#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C TZ=UTC
cd /r4
echo '1677af9c26ea69597fc2f56c5211774320d3dfe91bf16b1df0e1df0dbc19fbaa  private.sha256' | sha256sum -c --quiet
sha256sum -c --quiet private.sha256
test ! -w /r4/cache
test ! -w "$E/Cell/PPUThread.cpp"
cp -a --no-preserve=ownership cache/* cache/.[!.]* "$B/"
cp -a --no-preserve=ownership emucap/* "$E/emucap/"
cd "$B"
sha256sum -c --quiet <<'EOF'
438c8819ca7be58fc97ff65d4398631cd399599963cc66730d262cb5cda08cd2  bin/rpcs3
c316af7d9a54d000875cfcc743ced5b7503d289eeb3ffd0b8e170e81c9b48073  plan.ninja
eac36a3403f67cc956a7b0009b3663b6054b0714d082c754ec4620a34a9972ff  .ninja_deps
8e20edd768bf47942c6305e7d4599e9421fc47414c74490328413461c6b1616e  .ninja_log
f3f0e86f485256594b35b59182ec0600695bde70d56845f8eff6fc83fe9bbff3  CMakeFiles/rules.ninja
d988a06f4d818cb45b024628adc8dea3a9e9e2f8c05c6d7113ddf7c3ab21b683  CMakeFiles/VerifyGlobs.cmake
EOF
cmp build.ninja plan.ninja
python3 -B /out/apply.py "$E"
python3 -B /out/prepare.py "$E"
stamp=$(stat -c %y CMakeFiles/cmake.verify_globs)
cmake -P CMakeFiles/VerifyGlobs.cmake
test "$stamp" = "$(stat -c %y CMakeFiles/cmake.verify_globs)"
obj=rpcs3/Emu/CMakeFiles/rpcs3_emu.dir
ninja -f plan.ninja -n -j1 "$obj/CXX.dd" > /tmp/scan
head -c 800 /tmp/scan
test "$(wc -l < /tmp/scan)" = 2
grep -Eq '^\[1/2\] Scanning .*/emucap/emucap_rpcs3.cpp for CXX dependencies$' /tmp/scan
grep -Fxq "[2/2] Generating CXX dyndep file $obj/CXX.dd" /tmp/scan
ninja -f plan.ninja -j1 -l7 "$obj/CXX.dd"
ninja -f plan.ninja -n -j1 rpcs3 > /tmp/plan
head -c 800 /tmp/plan
diff -u - /tmp/plan <<EOF
[1/3] Building CXX object $obj/emucap/emucap_rpcs3.cpp.o
[2/3] Linking CXX static library rpcs3/Emu/librpcs3_emu.a
[3/3] Linking CXX executable bin/rpcs3
EOF
ninja -f plan.ninja -j1 -l7 rpcs3
ninja -f plan.ninja -n -j1 rpcs3 | grep -Fx 'ninja: no work to do.'
python3 -B /out/prepare.py "$E" --publish
echo "Peak bytes $(cat /sys/fs/cgroup/memory.peak)"
cat /sys/fs/cgroup/cpu.stat
