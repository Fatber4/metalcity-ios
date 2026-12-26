param([Parameter(Mandatory=$true)][string]$GameDirectory,
      [Parameter(Mandatory=$true)][string]$OutputDirectory,
      [string]$EntryModule)
$ErrorActionPreference = 'Stop'
$analyzerArgs = @('--game-directory', $GameDirectory, '--output', $OutputDirectory)
if ($EntryModule) { $analyzerArgs += @('--entry-module', $EntryModule) }
& python (Join-Path $PSScriptRoot 'analyze_title.py') @analyzerArgs
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
