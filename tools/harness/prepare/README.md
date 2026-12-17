# PS3 Demo Disc preparation

Run from the PS3 repository with an exclusive, verified Sweet Storage lease in
`HELWORKS_SWEET_TEMP`. Use fresh `pair` and `managed` destinations within
`builds/helengine-ps3/ps3/harness`. The existing native PS3 build is untouched.
The scripts expect the sibling engine checkout, the local Demo Disc project,
the PS1 menu fixture and its published Windows build CLI and C++ converter,
the locally locked Docker SDK and its Cg dependencies.

```powershell
$env:TEMP=$env:TMP=$env:TMPDIR=$env:DOTNET_CLI_HOME=$env:HELWORKS_SWEET_TEMP
$p='tools/harness/prepare'
$root = & "$p/new_pair.ps1"
python -B "$p/prepare_pair.py" $root
if ($LASTEXITCODE) { throw 'PS3 staging failed' }
python -B "$p/verify.py"
python -B "$p/test_gameplay.py"
```

The private menu projects use the standard PS3 graphics and debug build
profiles and default big-endian C++ conversion. A and B differ by the gain
constant from 3 to 5. The CLI resolves shader work inside the lease.
The dedicated PowerShell launcher override points to an unavailable program
so the asset builder stops before invoking the native build. The expected
failure is accepted only after staging. Each snapshot includes unmodified
generated C++, content, authored evidence and local logs that may name private
paths. The sibling native worker packages the content under `USRDIR/content`.

`verify.py` checks the retained source evidence, scene catalogs, shader
paths, routed menu, cooked scenario and generated header delta against the
input receipt `pair/pair.json`. Run without arguments for offline checks.
Use `with gameplay.Compiler() as compiler` and
`compiler.build(index, source_directory)` for the two Harness sources.
Consume the four C++ outputs inside the context. Header changes outside
the gain and changes to runtime requirements require a fresh conversion.
