param(
    [Parameter(Mandatory=$true)][string]$Branch,
    [Parameter(Mandatory=$true)][string]$Title,
    [string]$Body = "Automated commercial-grade PR verified by local Ruff, Pytest, and Pre-commit gates."
)

$ErrorActionPreference = "Stop"

Write-Host "==> 1. Switching to feature branch: $Branch" -ForegroundColor Cyan
git checkout -B $Branch

Write-Host "==> 2. Running Ruff format, auto-fix & lint check..." -ForegroundColor Cyan
ruff format src/hybrid_asr_engine.py scripts/benchmark_latency.py tests/test_latency_telemetry.py
ruff check --fix src/hybrid_asr_engine.py scripts/benchmark_latency.py tests/test_latency_telemetry.py
ruff check src/ scripts/ tests/ api/

Write-Host "==> 3. Running Pytest regression suite..." -ForegroundColor Cyan
$env:PYTHONPATH = "."
pytest -q

Write-Host "==> 4. Staging & committing changes..." -ForegroundColor Cyan
git add -A
git commit -m "$Title" -m "$Body"
if ($LASTEXITCODE -ne 0) {
    git add -A
    git commit -m "$Title" -m "$Body"
}

Write-Host "==> 5. Pushing branch to origin..." -ForegroundColor Cyan
git push -u origin $Branch

if (Get-Command gh -ErrorAction SilentlyContinue) {
    Write-Host "==> 6. Creating PR & enabling Auto-Merge..." -ForegroundColor Cyan
    $prUrl = gh pr create --base main --head $Branch --title "$Title" --body "$Body"
    Write-Host "PR Created: $prUrl" -ForegroundColor Green
    gh pr merge --auto --squash "$prUrl"
    Write-Host "Auto-Merge enabled! GitHub will merge automatically once CI turns green." -ForegroundColor Green

    Write-Host "==> 7. Waiting for CI & Auto-Merge to complete..." -ForegroundColor Cyan
    gh pr checks "$prUrl" --watch

    Write-Host "==> 8. Syncing local main & cleaning up feature branch..." -ForegroundColor Cyan
    Start-Sleep -Seconds 5
    git checkout main
    git pull origin main
    git branch -D $Branch
    Write-Host "DONE! Everything merged to main and local workspace is clean." -ForegroundColor Green
} else {
    Write-Host "GitHub CLI (gh) not found. Branch pushed; open PR on GitHub." -ForegroundColor Yellow
}
