"""Bind an R6 closing status to the exact bytes exported for its halted generation."""
from hashlib import sha256
import os
import re
if __package__:
    from . import census
else:
    import census

COUNT = 59904
STACK = [(128, 1), (131, 256), (128, 2), (131, 4), (128, 2), (131, 2), (128, 1)]


def plan(label, first, last):
    """Fail closed unless all six no-read pages bound the three expected stacks."""
    facts = census.verify(first, last)
    epoch = first.get("ppu_pause_epoch")
    if (not re.fullmatch(r"(boot|menu|scene)-[0-7]", label) or "vm_video" in first
            or type(epoch) is not int or epoch < 1 or type(last.get("ppu_pause_epoch")) is not int
            or epoch != last["ppu_pause_epoch"]):
        raise ValueError("video label or epoch")
    stack = []
    for start, stop, flags in census.decode(first["vm_flags4k"]):
        if 0xc0000 <= start < 0xd0000 and flags:
            if start != 0xc0000 or stop != start + COUNT or flags != 163:
                raise ValueError("video flags")
        if 0xd0000 <= start < 0xe0000 and flags:
            if start != 0xd0000 + sum(n for _, n in stack):
                raise ValueError("stack location")
            stack.append((flags, stop - start))
    guards = sum(n for value, n in STACK if value == 128)
    pages = facts["pages"]
    if (stack != STACK or pages["allocatedNoRead"] != guards or
            pages["allocatedNoReadAlias"] != guards or pages["videoReadableNotRead"] != COUNT
            or pages["videoReadableAlias"] != COUNT or
            (0xc0000, 0xc0000 + COUNT, 163) not in census.decode(first["vm_flags4k"])):
        raise ValueError("unexpected video or guard layout")
    facts.update(videoPages=COUNT, videoBytes=COUNT*4096, stackGuardPages=guards)
    return facts, f"{label}:{epoch}"


def arm(folder, label, first):
    """Publish one request atomically before the closing MCP status."""
    _, token = plan(label, first, first)
    directory = folder/"vm-video"
    staged = directory/"arm"
    if (directory/(label+".bin")).exists() or (directory/"request").exists():
        raise ValueError("duplicate video request")
    with staged.open("xb") as f:
        f.write(token.encode())
    os.rename(staged, directory/"request")


def verify(folder, label, first, last):
    """Rehash the independent file and match the digest returned inside the status."""
    facts, token = plan(label, first, last)
    directory = folder/"vm-video"
    path = directory/(label+".bin")
    if (directory.is_symlink() or path.is_symlink() or not path.is_file() or
            (directory/"request").exists() or (directory/"arm").exists()):
        raise ValueError("missing or incomplete video export")
    digest = sha256()
    with path.open("rb") as f:
        for _ in range(COUNT):
            block = f.read(4096)
            if len(block) != 4096:
                raise ValueError("short video file")
            digest.update(block)
        if f.read(1):
            raise ValueError("long video file")
    facts["videoSha256"] = digest.hexdigest()
    if last.get("vm_video") != f"{token}:{COUNT*4096}:{digest.hexdigest()}":
        raise ValueError("wrong video receipt")
    return facts
