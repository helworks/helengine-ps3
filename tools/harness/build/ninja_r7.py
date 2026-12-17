"""Allow exactly the two R7 units and their normal Ninja scan and link steps."""
from pathlib import Path
import subprocess

OBJ = "rpcs3/Emu/CMakeFiles/rpcs3_emu.dir"
UNITS = ("emucap/emucap_rpcs3.cpp","Cell/lv2/sys_rsx.cpp")


def check(plan,expected,tail):
    """Constrain both the unordered pair of source jobs and the ordered outputs."""
    size = len(expected)+len(tail)
    if len(plan)!=size:
        raise ValueError(plan[:6])
    jobs = []
    for i,line in enumerate(plan,1):
        prefix = f"[{i}/{size}] "
        if not line.startswith(prefix):
            raise ValueError(line)
        jobs.append(line[len(prefix):])
    if sorted(jobs[:len(expected)])!=sorted(expected) or jobs[len(expected):]!=tail:
        raise ValueError(jobs)


def perform(target,expected,tail):
    """Preserve one-worker operation and refuse additional compilation or regeneration."""
    args = ["ninja","-f","plan.ninja","-j1","-l7",target]
    preview = subprocess.check_output(args+["-n"],text=True).splitlines()
    check(preview,expected,tail)
    subprocess.run(args,check=True)


if __name__=="__main__":
    root = Path.cwd().parent/"rpcs3/Emu"
    perform(OBJ+"/CXX.dd",[f"Scanning {root/name} for CXX dependencies" for name in UNITS],
            [f"Generating CXX dyndep file {OBJ}/CXX.dd"])
    perform("rpcs3",[f"Building CXX object {OBJ}/{name}.o" for name in UNITS],
            ["Linking CXX static library rpcs3/Emu/librpcs3_emu.a","Linking CXX executable bin/rpcs3"])
    final = subprocess.check_output(["ninja","-f","plan.ninja","-j1","-n","rpcs3"],text=True)
    if final.strip()!="ninja: no work to do.":
        raise ValueError(final[:900])
