# Create the private project pair and compile only the managed PS3 builder.
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path "$PSScriptRoot\..\..\..").Path
$lease = (Resolve-Path -LiteralPath $env:HELWORKS_SWEET_TEMP).Path
if ((Split-Path -Parent $lease) -ne 'C:\sweet-temp' -or
    ((Get-Item -LiteralPath $lease).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
    throw 'Supply the verified Sweet Storage lease.'
}
$env:TEMP=$env:TMP=$env:TMPDIR=$env:DOTNET_CLI_HOME=$lease
$env:NUGET_PACKAGES="$HOME\.nuget\packages"
$env:DOTNET_CLI_TELEMETRY_OPTOUT='1'
$env:DOTNET_NOLOGO='1'
$env:DOTNET_CLI_WORKLOAD_UPDATE_NOTIFY_DISABLE='1'
$env:DOTNET_GENERATE_ASPNET_CERTIFICATE='false'
$env:DOTNET_PROCESSOR_COUNT='2'
$env:MSBUILDDISABLENODEREUSE='1'
$env:DOTNET_CLI_USE_MSBUILD_SERVER='0'
$env:PYTHONDONTWRITEBYTECODE='1'
$project = python -B "$root\..\helengine-ps1\tools\harness\ps1-code\menu-route\prepare.py"
if ($LASTEXITCODE) { throw 'Demo Disc pair preparation failed' }
# PowerShell 5 converts even a blank .NET first-run stderr line to a terminating error.
$ErrorActionPreference = 'Continue'
dotnet build "$root\builder\helengine.ps3.builder.csproj" --artifacts-path "$lease\managed" -m:2 -p:UseSharedCompilation=false -p:NuGetAudit=false --source $env:NUGET_PACKAGES -v:q *> "$lease\build-managed.log"
if (-not $? -or $LASTEXITCODE) { throw 'PS3 managed builder failed' }
$ErrorActionPreference = 'Stop'
Write-Output $project
