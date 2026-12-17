param(
    [Parameter(Mandatory=$true)][string]$Branch,
    [Parameter(Mandatory=$true)][string]$Title,
    [string]$Body = "Automated PR verified by local Ruff, Pytest, Pre-commit, and GitHub CI.",
    [switch]$AllowDataChanges
)

$ErrorActionPreference = "Stop"

function Assert-ExitCode([string]$Step) {
    if ($LASTEXITCODE -ne 0) {
        throw "$Step failed with exit code $LASTEXITCODE"
    }
}

if (-not $AllowDataChanges) {
    $dirtyData = git status --porcelain -- data/
    if ($dirtyData) {
        throw "Uncommitted changes detected under data/. Handle them separately or pass -AllowDataChanges.`n$dirtyData"
    }
}

Write-Host "==> 1. Switching to feature branch: $Branch" -ForegroundColor Cyan
git checkout -B $Branch
Assert-ExitCode "git checkout -B $Branch"

Write-Host "==> 2. Running Ruff format & lint on changed files..." -ForegroundColor Cyan
$changedPy = @()
$changedPy += git diff --name-only --diff-filter=ACMR HEAD -- "*.py"
$changedPy += git diff --name-only --diff-filter=ACMR main...HEAD -- "*.py"
$changedPy += git ls-files --others --exclude-standard -- "*.py"
$changedPy = @($changedPy | Where-Object { $_ -and (Test-Path $_) } | Sort-Object -Unique)

if ($changedPy.Count -gt 0) {
    ruff format @changedPy
    Assert-ExitCode "ruff format"
    ruff check --fix @changedPy
    Assert-ExitCode "ruff check --fix"
}
ruff check src/ scripts/ tests/ api/
Assert-ExitCode "ruff check"

Write-Host "==> 3. Running Pytest regression suite..." -ForegroundColor Cyan
$env:PYTHONPATH = "."
pytest -q
Assert-ExitCode "pytest"

Write-Host "==> 4. Staging & committing changes..." -ForegroundColor Cyan
if (-not $AllowDataChanges) {
    $dirtyDataAfter = git status --porcelain -- data/
    if ($dirtyDataAfter) {
        throw "Tests left uncommitted changes under data/. Aborting commit.`n$dirtyDataAfter"
    }
}
git add -A
Assert-ExitCode "git add"
$staged = git diff --cached --name-only
if (-not $staged) {
    throw "No staged changes to commit."
}
git commit -m "$Title" -m "$Body"
if ($LASTEXITCODE -ne 0) {
    Write-Host "Pre-commit modified files; re-staging and retrying commit once..." -ForegroundColor Yellow
    git add -A
    Assert-ExitCode "git add (retry)"
    git commit -m "$Title" -m "$Body"
    Assert-ExitCode "git commit (retry)"
}

Write-Host "==> 5. Pushing branch to origin..." -ForegroundColor Cyan
git push -u origin $Branch
Assert-ExitCode "git push"

if (Get-Command gh -ErrorAction SilentlyContinue) {
    Write-Host "==> 6. Creating PR & enabling Auto-Merge..." -ForegroundColor Cyan
    $prUrl = (gh pr create --base main --head $Branch --title "$Title" --body "$Body").Trim()
    Assert-ExitCode "gh pr create"
    Write-Host "PR Created: $prUrl" -ForegroundColor Green
    gh pr merge --auto --squash "$prUrl"
    Assert-ExitCode "gh pr merge --auto"

    Write-Host "==> 7. Waiting for CI checks..." -ForegroundColor Cyan
    Start-Sleep -Seconds 3
    gh pr checks "$prUrl" --watch
    Assert-ExitCode "gh pr checks --watch"

    Write-Host "==> 8. Confirming PR reached MERGED state..." -ForegroundColor Cyan
    $merged = $false
    for ($i = 0; $i -lt 36; $i++) {
        $state = (gh pr view "$prUrl" --json state --jq .state).Trim()
        Assert-ExitCode "gh pr view"
        if ($state -eq "MERGED") {
            $merged = $true
            break
        }
        if ($state -eq "CLOSED") {
            throw "PR $prUrl was CLOSED without merging. Keeping branch '$Branch'."
        }
        Start-Sleep -Seconds 5
    }
    if (-not $merged) {
        throw "Timed out waiting for PR $prUrl to merge. Keeping branch '$Branch'."
    }

    Write-Host "==> 9. Syncing local main & cleaning up feature branch..." -ForegroundColor Cyan
    git checkout main
    Assert-ExitCode "git checkout main"
    git pull --ff-only origin main
    Assert-ExitCode "git pull --ff-only origin main"
    git branch -D $Branch
    Assert-ExitCode "git branch -D $Branch"
    Write-Host "DONE! Confirmed MERGED ($prUrl), local main updated, branch cleaned." -ForegroundColor Green
} else {
    Write-Host "GitHub CLI (gh) not found. Branch pushed; open PR on GitHub." -ForegroundColor Yellow
}
