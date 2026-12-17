"""Limit the incremental rebuild to the known RPCS3 adapters and their link targets."""
from pathlib import Path
import re
import subprocess

UNITS = ("main.cpp","Emu/Cell/PPUModule.cpp","Emu/Cell/Modules/cellGcmSys.cpp",
         "Emu/Cell/lv2/sys_fs.cpp","Emu/RSX/RSXThread.cpp","Emu/RSX/RSXFIFO.cpp",
         "Emu/emucap/emucap_rpcs3_time.cpp","Emu/emucap/emucap_rpcs3.cpp",
         "Emu/emucap/emucap_producer.cpp")
CORE = "rpcs3/Emu/CMakeFiles/rpcs3_emu.dir/"
APP = "rpcs3/CMakeFiles/rpcs3.dir/"


def check(lines):
    """Allow scans and C++ builds only for the reviewed translation units."""
    allowed = {"Generating CXX dyndep file "+folder+"CXX.dd" for folder in (CORE,APP)}
    allowed.update(("Linking CXX static library rpcs3/Emu/librpcs3_emu.a",
                    "Linking CXX executable bin/rpcs3"))
    for name in UNITS:
        obj = CORE+name[4:] if name.startswith("Emu/") else APP+name
        allowed.add("Building CXX object "+obj+".o")
        allowed.add("Scanning "+str(Path.cwd().parent/"rpcs3"/name)+" for CXX dependencies")
    for line in lines:
        if re.sub(r"^\[\d+/\d+\] ","",line) not in allowed:
            raise ValueError("unexpected action "+line[:300])


def build():
    """Dry run each target immediately before executing it with one worker."""
    for targets in ([CORE+"CXX.dd"],[APP+"CXX.dd"],["rpcs3"]):
        command = ["ninja","-f","plan.ninja","-j1","-l7",*targets]
        lines = subprocess.check_output(command+["-n"],text=True).splitlines()
        print(*lines[:22],sep="\n",flush=True)
        check(lines)
        subprocess.run(command,check=True)


if __name__=="__main__":
    build()
