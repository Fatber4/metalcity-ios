[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$GenericIpa,
    [string]$Library = 'build/windows-aot-multimodule/metalcity_aot_multimodule.dylib',
    [string]$Manifest = 'build/windows-aot-multimodule/aot-multimodule-build-manifest.json',
    [string]$OutputIpa = 'build/windows-aot-multimodule/MetalCity-aot-multimodule-unsigned.ipa',
    [string]$Python = 'python'
)

$ErrorActionPreference = 'Stop'
$pythonCommand = Get-Command -Name $Python -CommandType Application | Select-Object -First 1
& $pythonCommand.Source (Join-Path $PSScriptRoot 'aot_multimodule.py') package $GenericIpa $Library $Manifest $OutputIpa
if ($LASTEXITCODE -ne 0) { throw "Multi-module AOT packaging failed (exit $LASTEXITCODE)." }
