[CmdletBinding()]
param(
    [string]$LlvmBin = $env:METALCITY_LLVM_BIN,
    [string]$SdkRoot = $env:METALCITY_IOS_SDK,
    [string]$Python = 'python',
    [string]$OutputDir = 'build/windows-ios'
)

$ErrorActionPreference = 'Stop'
$pythonCommand = Get-Command -Name $Python -CommandType Application | Select-Object -First 1
$arguments = @((Join-Path $PSScriptRoot 'ios_toolchain.py'), 'build', '--output-dir', $OutputDir)
if ($LlvmBin) { $arguments += @('--llvm-bin', $LlvmBin) }
if ($SdkRoot) { $arguments += @('--sdk-root', $SdkRoot) }
& $pythonCommand.Source @arguments
if ($LASTEXITCODE -ne 0) { throw "iOS ARM64 build failed (exit $LASTEXITCODE)." }
