[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$GenericIpa,
    [Parameter(Mandatory)][string]$Library,
    [string]$OutputIpa = 'build/windows-ios/MetalCity-test-unsigned.ipa',
    [string]$Python = 'python',
    [string]$GameFolder
)

$ErrorActionPreference = 'Stop'
$pythonCommand = Get-Command -Name $Python -CommandType Application | Select-Object -First 1
$packageArguments = @('package', $GenericIpa, $Library, $OutputIpa)
if ($PSBoundParameters.ContainsKey('GameFolder')) {
    if ([string]::IsNullOrWhiteSpace($GameFolder)) { throw 'GameFolder must be a non-empty path.' }
    $packageArguments += @('--game-folder', $GameFolder)
}
& $pythonCommand.Source (Join-Path $PSScriptRoot 'ios_toolchain.py') @packageArguments
if ($LASTEXITCODE -ne 0) { throw "IPA packaging failed (exit $LASTEXITCODE)." }
