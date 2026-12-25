[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$GenericIpa,
    [string]$Library = 'build/windows-aot/metalcity_aot.dylib',
    [string]$Manifest = 'build/windows-aot/aot-build-manifest.json',
    [string]$OutputIpa = 'build/windows-aot/MetalCity-aot-unsigned.ipa',
    [string]$Python = 'python'
)

$ErrorActionPreference = 'Stop'
$pythonCommand = Get-Command -Name $Python -CommandType Application | Select-Object -First 1
& $pythonCommand.Source (Join-Path $PSScriptRoot 'aot_fixture.py') package $GenericIpa $Library $Manifest $OutputIpa
if ($LASTEXITCODE -ne 0) { throw "AOT IPA packaging failed (exit $LASTEXITCODE)." }
