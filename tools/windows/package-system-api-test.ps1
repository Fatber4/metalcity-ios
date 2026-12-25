[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$GenericIpa,
    [string]$Library = 'build/windows-system-api/metalcity_system_probe.dylib',
    [string]$Manifest = 'build/windows-system-api/system-api-build-manifest.json',
    [string]$OutputIpa = 'build/windows-system-api/MetalCity-system-api-unsigned.ipa',
    [string]$Python = 'python'
)
$ErrorActionPreference = 'Stop'
$command = Get-Command $Python -CommandType Application | Select-Object -First 1
& $command.Source (Join-Path $PSScriptRoot 'aot_system.py') package $GenericIpa $Library $Manifest $OutputIpa
if ($LASTEXITCODE -ne 0) { throw 'System API packaging failed.' }
