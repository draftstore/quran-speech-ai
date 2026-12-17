param(
    [ValidateSet("tier1_bengali_hujurs", "tier1_qaris", "tier2_learner")]
    [string]$Tier = "tier1_bengali_hujurs",
    [switch]$Upload
)

$ErrorActionPreference = "Stop"
$env:PYTHONPATH = "."

if ($Upload) {
    .\venv\Scripts\python.exe .\scripts\sync_hf_dataset.py --tier $Tier --upload
} else {
    .\venv\Scripts\python.exe .\scripts\sync_hf_dataset.py --tier $Tier
}
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}
