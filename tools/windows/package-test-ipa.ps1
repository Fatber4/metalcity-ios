[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$GenericIpa,
    [Parameter(Mandatory)][string]$Library,
    [string]$OutputIpa = 'build/windows-ios/MetalCity-test-unsigned.ipa',
    [string]$Python = 'python'
)

$ErrorActionPreference = 'Stop'
$pythonCommand = Get-Command -Name $Python -CommandType Application | Select-Object -First 1
& $pythonCommand.Source (Join-Path $PSScriptRoot 'ios_toolchain.py') package $GenericIpa $Library $OutputIpa
if ($LASTEXITCODE -ne 0) { throw "IPA packaging failed (exit $LASTEXITCODE)." }
