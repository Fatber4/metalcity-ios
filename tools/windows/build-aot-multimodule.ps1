[CmdletBinding()]
param(
    [string]$LlvmBin = $env:METALCITY_LLVM_BIN,
    [string]$SdkRoot = $env:METALCITY_IOS_SDK,
    [string]$Upstream = $env:METALCITY_AOT_UPSTREAM,
    [string]$Python = 'python',
    [string]$OutputDir = 'build/windows-aot-multimodule',
    [switch]$KeepIntermediates
)

$ErrorActionPreference = 'Stop'
& (Join-Path $PSScriptRoot 'build-aot-fixture.ps1') -MultiModuleFixture -LlvmBin $LlvmBin -SdkRoot $SdkRoot `
    -Upstream $Upstream -Python $Python -OutputDir $OutputDir -KeepIntermediates:$KeepIntermediates
