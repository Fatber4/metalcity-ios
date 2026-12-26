[CmdletBinding()]
param(
    [string]$LlvmBin = $env:METALCITY_LLVM_BIN,
    [string]$SdkRoot = $env:METALCITY_IOS_SDK,
    [string]$Upstream = $env:METALCITY_AOT_UPSTREAM,
    [string]$Python = 'python',
    [string]$OutputDir = 'build/windows-aot',
    [switch]$KeepIntermediates,
    [switch]$RuntimeFixture,
    [switch]$MultiModuleFixture,
    [switch]$SystemApiFixture,
    [switch]$GuestSSDFixture,
    [switch]$LargeStreamFixture,
    [switch]$XboxClockFixture
)

$ErrorActionPreference = 'Stop'

function Initialize-MetalCityMsvcLibraries {
    # Keep an initialized Developer PowerShell environment when it has the required libraries.
    $required = @('msvcrt.lib', 'ucrt.lib', 'kernel32.lib')
    $libraryPaths = @($env:LIB -split ';' | Where-Object { $_ } | ForEach-Object { $_.Trim('"') })
    $missing = @($required | Where-Object {
        $library = $_
        -not ($libraryPaths | Where-Object { Test-Path -LiteralPath (Join-Path $_ $library) -PathType Leaf })
    })
    if ($missing.Count -eq 0) { return }

    $programFilesX86 = [Environment]::GetEnvironmentVariable('ProgramFiles(x86)')
    $vswhere = Join-Path $programFilesX86 'Microsoft Visual Studio/Installer/vswhere.exe'
    if (-not (Test-Path -LiteralPath $vswhere -PathType Leaf)) {
        throw 'Visual Studio Installer was not found. Install the x64 MSVC C++ Build Tools and a Windows SDK.'
    }
    $installations = & $vswhere -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
    if ($LASTEXITCODE -ne 0) { throw 'vswhere could not locate Visual Studio C++ Build Tools.' }
    $toolset = $null
    foreach ($installation in $installations) {
        $toolsets = Get-ChildItem -LiteralPath (Join-Path $installation 'VC/Tools/MSVC') -Directory -ErrorAction SilentlyContinue |
            Where-Object { $_.Name -match '^\d+\.\d+\.\d+$' } | Sort-Object { [version]$_.Name } -Descending
        foreach ($candidate in $toolsets) {
            $linker = Join-Path $candidate.FullName 'bin/HostX64/x64/link.exe'
            if (-not (Test-Path -LiteralPath $linker -PathType Leaf)) { continue }
            foreach ($variant in @('lib/x64', 'lib/onecore/x64')) {
                $runtime = Join-Path $candidate.FullName $variant
                if (Test-Path -LiteralPath (Join-Path $runtime 'msvcrt.lib') -PathType Leaf) {
                    $toolset = $candidate
                    break
                }
            }
            if ($toolset) { break }
        }
        if ($toolset) { break }
    }
    if (-not $toolset) { throw 'No x64 MSVC linker and msvcrt.lib were found. Repair the MSVC C++ Build Tools in Visual Studio Installer.' }

    $kitsRoot = (Get-ItemProperty 'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows Kits\Installed Roots' -ErrorAction SilentlyContinue).KitsRoot10
    if (-not $kitsRoot) { $kitsRoot = Join-Path $programFilesX86 'Windows Kits/10' }
    $sdk = Get-ChildItem -LiteralPath (Join-Path $kitsRoot 'Lib') -Directory -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -match '^\d+\.\d+\.\d+\.\d+$' -and
            (Test-Path -LiteralPath (Join-Path $_.FullName 'ucrt/x64/ucrt.lib') -PathType Leaf) -and
            (Test-Path -LiteralPath (Join-Path $_.FullName 'um/x64/kernel32.lib') -PathType Leaf) } |
        Sort-Object { [version]$_.Name } -Descending | Select-Object -First 1
    if (-not $sdk) { throw 'No Windows SDK with x64 UCRT and desktop import libraries was found. Install a Windows SDK in Visual Studio Installer.' }

    $extraPaths = @($runtime, (Join-Path $sdk.FullName 'ucrt/x64'), (Join-Path $sdk.FullName 'um/x64'))
    $env:LIB = ($extraPaths + $libraryPaths) -join ';'
    $env:CARGO_TARGET_X86_64_PC_WINDOWS_MSVC_LINKER = $linker
    Write-Output "Using MSVC $($toolset.Name) and Windows SDK $($sdk.Name) for the Rust host build."
}

Initialize-MetalCityMsvcLibraries
$pythonCommand = Get-Command -Name $Python -CommandType Application | Select-Object -First 1
$scriptName = if ($XboxClockFixture) {
    'aot_xbox_clock.py'
} elseif ($GuestSSDFixture -or $LargeStreamFixture) {
    'aot_guest_ssd.py'
} elseif ($SystemApiFixture) {
    'aot_system.py'
} elseif ($MultiModuleFixture) {
    'aot_multimodule.py'
} elseif ($RuntimeFixture) {
    'aot_runtime.py'
} else {
    'aot_fixture.py'
}
$arguments = @((Join-Path $PSScriptRoot $scriptName), 'build', '--output-dir', $OutputDir)
if ($LargeStreamFixture) { $arguments += '--large' }
if ($LlvmBin) { $arguments += @('--llvm-bin', $LlvmBin) }
if ($SdkRoot) { $arguments += @('--sdk-root', $SdkRoot) }
if ($Upstream) { $arguments += @('--upstream', $Upstream) }
if ($KeepIntermediates -and -not $XboxClockFixture) { $arguments += '--keep-intermediates' }
& $pythonCommand.Source @arguments
if ($LASTEXITCODE -ne 0) { throw "BareMetalVI AOT fixture build failed (exit $LASTEXITCODE)." }
