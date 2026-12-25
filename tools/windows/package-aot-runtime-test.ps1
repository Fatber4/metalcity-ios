[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$GenericIpa,
    [string]$Library = 'build/windows-aot-runtime/metalcity_aot_runtime.dylib',
    [string]$Manifest = 'build/windows-aot-runtime/aot-runtime-build-manifest.json',
    [string]$OutputIpa = 'build/windows-aot-runtime/MetalCity-aot-runtime-unsigned.ipa',
    [string]$Python = 'python'
)

$ErrorActionPreference = 'Stop'
$pythonCommand = Get-Command -Name $Python -CommandType Application | Select-Object -First 1
& $pythonCommand.Source (Join-Path $PSScriptRoot 'aot_runtime.py') package $GenericIpa $Library $Manifest $OutputIpa
if ($LASTEXITCODE -ne 0) { throw "AOT runtime IPA packaging failed (exit $LASTEXITCODE)." }
