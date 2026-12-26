param(
    [string]$OutputDirectory = (Get-Location).Path,
    [long]$SizeBytes = 4311744512
)
$ErrorActionPreference = 'Stop'
& python (Join-Path $PSScriptRoot 'large_stream_data.py') --output-dir $OutputDirectory --size $SizeBytes
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
