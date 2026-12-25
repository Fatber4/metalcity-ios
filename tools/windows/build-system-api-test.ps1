[CmdletBinding()]
param(
    [string]$LlvmBin = $env:METALCITY_LLVM_BIN,
    [string]$SdkRoot = $env:METALCITY_IOS_SDK,
    [string]$Upstream = $env:METALCITY_AOT_UPSTREAM,
    [string]$Python = 'python',
    [string]$OutputDir = 'build/windows-system-api',
    [switch]$KeepIntermediates
)
$ErrorActionPreference = 'Stop'
$command = Get-Command $Python -CommandType Application | Select-Object -First 1
$arguments = @((Join-Path $PSScriptRoot 'aot_system.py'), 'build', '--output-dir', $OutputDir)
if ($LlvmBin) { $arguments += @('--llvm-bin', $LlvmBin) }
if ($SdkRoot) { $arguments += @('--sdk-root', $SdkRoot) }
if ($Upstream) { $arguments += @('--upstream', $Upstream) }
if ($KeepIntermediates) { $arguments += '--keep-intermediates' }
& $command.Source @arguments
if ($LASTEXITCODE -ne 0) { throw 'System API build failed.' }
