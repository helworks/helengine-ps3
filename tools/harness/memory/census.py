"""Validate the R5 metadata and the precise R4 byte-read plan."""
from collections import Counter
import re

PAGES = 1 << 20


def decode(text, limit=255):
    """Return canonical (start, exclusive end, value) runs in page units."""
    if type(text) is not str or not 0 < len(text) <= 32768:
        raise ValueError("invalid census size")
    rows = []
    start = 0
    for item in text.split(","):
        if not re.fullmatch(r"[1-9][0-9]{0,6}:(0|[1-9][0-9]{0,2})", item):
            raise ValueError("invalid census syntax")
        count, value = map(int, item.split(":"))
        if value > limit or start + count > PAGES or rows and rows[-1][2] == value:
            raise ValueError("invalid census run")
        rows.append((start, start + count, value))
        start += count
    if start != PAGES:
        raise ValueError("incomplete census")
    return rows


def verify(before, after):
    """Bind the exact read plan to two complete, equal metadata snapshots."""
    for key in ("ppu_pages4k", "vm_flags4k", "vm_backing4k"):
        if type(before.get(key)) is not str or before[key] != after.get(key):
            raise ValueError("missing or unstable " + key)
    permissions = decode(before["vm_flags4k"])
    mapping = decode(before["vm_backing4k"], 63)
    totals = Counter(unallocated=0, allocatedNoRead=0, videoReadableNotRead=0,
                     readable=0, readableAlias=0, videoReadableAlias=0,
                     allocatedNoReadAlias=0, unallocatedAlias=0)
    spans = []
    a = b = page = 0
    while page < PAGES:
        _, end, flags = permissions[a]
        _, stop, bits = mapping[b]
        bound = next(k for k in (0xc0000, 0xd0000, 0xe0000, PAGES) if k > page)
        top = min(end, stop, bound)
        count = top - page
        if bits and not bits & 1 or bits & 32 and bits & 24 != 24:
            raise ValueError("impossible mirror metadata")
        alias = bits & 59 == 59
        if not flags & 128:
            role = "unallocated"
        elif not flags & 1:
            role = "allocatedNoRead"
        elif 0xc0000 <= page < 0xd0000:
            role = "videoReadableNotRead"
        else:
            if not alias or page < 16 or page >= 0xe0000:
                raise ValueError(f"unverified read plan at page {page:#x}, backing={bits}")
            role = "readable"
            if spans and spans[-1][1] == page:
                spans[-1][1] = top
            else:
                spans.append([page, top])
        totals[role] += count
        if alias:
            totals["videoReadableAlias" if role == "videoReadableNotRead" else role+"Alias"] += count
        page = top
        a += page == end
        b += page == stop
    if not spans or before["ppu_pages4k"] != ",".join(f"{i}+{j-i}" for i, j in spans):
        raise ValueError("read map differs from census")
    return dict(pages=dict(totals), plannedBytes=4096 * totals["readable"],
                metadataPages=PAGES, coverage_complete=False)
