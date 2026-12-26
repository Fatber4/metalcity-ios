param([Parameter(Mandatory=$true)][string]$GameDirectory,
      [Parameter(Mandatory=$true)][string]$OutputDirectory)
$ErrorActionPreference = 'Stop'
& python (Join-Path $PSScriptRoot 'analyze_title.py') --game-directory $GameDirectory --output $OutputDirectory
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
