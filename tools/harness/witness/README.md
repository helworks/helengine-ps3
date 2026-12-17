# PPU Code witness

Run from the PS3 repository with TEMP, TMP, TMPDIR and HELWORKS_SWEET_TEMP
set to a verified private Sweet Storage lease.

```powershell
$env:PS3_WITNESS_PAIR = (Resolve-Path ../builds/helengine-ps3/ps3/harness/iteration/native).Path
python -B tools/harness/witness/ppu.py "$env:PS3_WITNESS_PAIR/00" "$env:PS3_WITNESS_PAIR/01"
python -B tools/harness/witness/test_ppu.py
```

The tests skip the native pair when PS3_WITNESS_PAIR is absent. The CLI
checks both SELF headers, the debug SELF text against the unstripped ELF,
and selected descriptors, tables and constants in the debug SELF. Keep the
disc verifier's separate receipt and content checks. The normal SELF header
check alone cannot attest its encrypted payload.

The reviewed pair changes one instruction in the entire PPU text section.
At PresentCode + 0x34 the shift of Tick changes from one bit to two bits.
The following instructions add the original Tick and one. The formatter's
TOC loads must resolve to revision 1 and the corresponding gain 3 or 5.
The linked addresses are resolved separately for each build.

## Frozen guest

With tools/harness on the Python path, pass a reader implementing
`read('vm', address, length) -> bytes`. Record all requests and responses
under the same frozen guest identity and frame for each observation.

```python
from witness.ppu import Binding, verify_pair

a, b = Binding(native / "00"), Binding(native / "01")
pair = verify_pair(a, b)
identity = a.code(read)
menu = a.sample(read, "menu")
# After the host advances and freezes the same guest in Code
scene = a.sample(read, "scene")
```

Use the matching binding for each launch. Compare multiple observations
at distinct frozen frames to establish counter progress. All pointers are
big-endian 64-bit words in the main VM. Starting at Core::Instance, follow
Core +32 to ObjectManager and +24 to Updateables. The vector's begin, end
and capacity occupy offsets 8, 16 and 24. The unique matching IUpdateable
has a secondary vptr at the class table +144. Subtract 64 from its receiver
and verify the primary vptr and OwnerCore. Core +608 holds elapsed seconds.

The scene must have scenario 6 at +76, a state pointer at +128, and Tick
at state +8. Text pointers at +144, +152 and +160 expose the game updates,
revision with gain, and result strings through TextComponent +112.
An incomplete update can produce a mismatch. Preserve the failed observation
and use a separate frozen frame to investigate.

Registration, matching VM instructions and live HUD data provide state
evidence. They cannot certify a PC hit, count executed instructions or prove
that a GPU frame already presents the observed HUD. A proof requiring such
evidence needs an independent observation.
