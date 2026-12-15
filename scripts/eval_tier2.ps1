param(
    [double]$Threshold = -2.0,
    [switch]$SyncHF
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

Write-Host "==> 1. Running Tier-2 Continuous Evaluation Harness (Threshold=$Threshold)..." -ForegroundColor Cyan
$env:PYTHONPATH = "."
.\venv\Scripts\python.exe .\scripts\run_tier2_eval.py --threshold $Threshold

if ($SyncHF) {
    Write-Host "`n==> 2. Syncing Tier-2 Golden Set to private Hugging Face dataset..." -ForegroundColor Cyan
    .\venv\Scripts\python.exe .\scripts\sync_tier2_hf.py
}

Write-Host "`n==> 3. Latest Evaluation Report (reports/tier2_eval_latest.md):" -ForegroundColor Green
Get-Content -Path ".\reports\tier2_eval_latest.md" -Encoding UTF8
