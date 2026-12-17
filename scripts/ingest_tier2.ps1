param(
    [int]$Surah = 0,
    [int]$Limit = 0,
    [string]$SpeakerId = "",
    [switch]$SyncHF
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$env:PYTHONPATH = "."

$argsList = @(".\scripts\ingest_tier2.py")
if ($Surah -gt 0) { $argsList += @("--surah", "$Surah") }
if ($Limit -gt 0) { $argsList += @("--limit", "$Limit") }
if ($SpeakerId) { $argsList += @("--speaker-id", "$SpeakerId") }

.\venv\Scripts\python.exe @argsList
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

if ($SyncHF) {
    .\scripts\sync_hf.ps1 -Tier tier2_learner -Upload
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
