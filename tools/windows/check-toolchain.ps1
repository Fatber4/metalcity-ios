[CmdletBinding()]
param(
    [string]$LlvmBin = $env:METALCITY_LLVM_BIN,
    [string]$SdkRoot = $env:METALCITY_IOS_SDK,
    [string]$Python = 'python'
)

$ErrorActionPreference = 'Stop'
$probeDirectory = Join-Path ([System.IO.Path]::GetTempPath()) ("metalcity-toolchain-" + [guid]::NewGuid())
try {
    & (Join-Path $PSScriptRoot 'build-test-library.ps1') -LlvmBin $LlvmBin -SdkRoot $SdkRoot -Python $Python -OutputDir $probeDirectory
    Write-Output 'Toolchain check passed. The probe compiled, linked and inspected an iOS ARM64 dylib.'
} finally {
    if ([System.IO.Directory]::Exists($probeDirectory)) {
        [System.IO.Directory]::Delete($probeDirectory, $true)
    }
}
