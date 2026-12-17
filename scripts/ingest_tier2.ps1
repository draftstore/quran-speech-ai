param(
    [int]$DefaultSurah = 78,
    [string]$SpeakerId = ""
)

$ErrorActionPreference = "Stop"
$env:PYTHONPATH = "."

if ($SpeakerId) {
    .\venv\Scripts\python.exe .\scripts\ingest_tier2.py --default-surah $DefaultSurah --speaker-id $SpeakerId
} else {
    .\venv\Scripts\python.exe .\scripts\ingest_tier2.py --default-surah $DefaultSurah
}
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}
