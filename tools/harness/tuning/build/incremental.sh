#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C TZ=UTC
cd /r4
echo '1677af9c26ea69597fc2f56c5211774320d3dfe91bf16b1df0e1df0dbc19fbaa  private.sha256' | sha256sum -c --quiet
sha256sum -c --quiet private.sha256
test ! -w /r4/cache
test ! -w "$E/Cell/PPUThread.cpp"
cp -a --no-preserve=ownership cache/* cache/.[!.]* "$B/"
cp -a --no-preserve=ownership /base/* "$(dirname "$E")/"
cp -af --no-preserve=ownership emucap/* "$E/emucap/"
cp -p Cell/{PPUThread,PPUTranslator}.cpp "$E/Cell/"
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
python3 -B /out/memory.py "$E"
python3 -B /out/apply.py "$E"
sha256sum -c --quiet <<EOF
9ab4d9484e888ff373ecb70b31ae34d588e27b96686dc4f8aefc191569d2b7db  $E/../main.cpp
c19b7c16763a0af33e4869c57143067240bb089384173726c0a7df2af1eaff75  $E/Cell/lv2/sys_fs.cpp
1b41ced962063132eceafbf10d401228f369b2c580166966ddc399a7d78c1eea  $E/emucap/emucap_producer.cpp
EOF
cp /out/helworks_io.h "$E/"
patch --batch --forward --fuzz=0 -p1 -d "$E/../.." -i /out/rpcs3-io.patch
python3 -B /out/prepare.py "$E/.."
stamp=$(stat -c %y CMakeFiles/cmake.verify_globs)
cmake -P CMakeFiles/VerifyGlobs.cmake
test "$stamp" = "$(stat -c %y CMakeFiles/cmake.verify_globs)"
python3 -B /out/ninja.py
ninja -f plan.ninja -n -j1 rpcs3 | grep -Fx 'ninja: no work to do.'
python3 -B /out/prepare.py "$E/.." --publish
echo "Peak bytes $(cat /sys/fs/cgroup/memory.peak)"
cat /sys/fs/cgroup/cpu.stat
