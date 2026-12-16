param(
    [int]$Surah = 0,
    [int]$Limit = 0,
    [switch]$SyncHF
)
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$env:PYTHONPATH = "."
$argsList = @(".\scripts\ingest_and_eval_tier1.py")
if ($Surah -gt 0) { $argsList += @("--surah", "$Surah") }
if ($Limit -gt 0) { $argsList += @("--limit", "$Limit") }
.\venv\Scripts\python.exe @argsList

if ($SyncHF) {
    .\venv\Scripts\python.exe .\scripts\sync_tier1_hf.py
}
