#!/bin/sh
# Debug deployment only. Reuse the player's compile and link rules without make_self.
set -eu
cd /slot/ram
mkdir tmp build
export TMPDIR=$PWD/tmp TEMP=$PWD/tmp TMP=$PWD/tmp
tar xf /slot/source.tar
tar xf /slot/fixed.tar
make -f session.mk warm > /slot/warm.log 2>&1
make -n -f session.mk -f /slot/quick.mk debug-edit > edit.sh
files="helengine_ps3.elf helengine_ps3.fake.self"
echo ready
while read -r index; do
    case "$index" in *[!0-9]*|'') exit 2 ;; esac
    cp /slot/edit/*.hpp /slot/edit/*.cpp game/
    sh -ex edit.sh > log 2>&1 || { cp log /slot/; exit 1; }
    (cd build && sha256sum $files; cd .. && sha256sum game/HarnessSceneComponent.hpp game/HarnessSceneComponent.cpp game/HarnessState.hpp game/HarnessState.cpp) > hashes &
    task=$!
    (cd build && cp $files /slot/)
    cp log phases /slot/
    wait "$task"
    cp hashes /slot/
    echo "$index"
done
