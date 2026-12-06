param(
    [Parameter(Mandatory = $true)]
    [ValidatePattern("^\d+\.\d+\.\d+$")]
    [string]$Version,

    [string]$Message = ""
)

$ErrorActionPreference = "Stop"
$Tag = "v$Version"

Write-Host "==> Starting QuranAI Release Pipeline for $Tag" -ForegroundColor Cyan

# 1. Ensure clean working tree
$status = git status --porcelain
if ($status) {
    Write-Error "Working tree is not clean. Commit or stash your changes before releasing."
    exit 1
}

# 2. Ensure tag does not already exist
$existingTag = git tag -l $Tag
if ($existingTag) {
    Write-Error "Tag $Tag already exists. Bump the version number."
    exit 1
}

# 3. Run local quality gates
Write-Host "==> Running Ruff lint..." -ForegroundColor Yellow
ruff check src/ scripts/ tests/ api/
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "==> Running Pytest suite..." -ForegroundColor Yellow
pytest -v
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

# 4. Create annotated tag and push
if (-not $Message) {
    $Message = "QuranAI Release $Tag (Surah 1 + Juz 30)"
}

Write-Host "==> Creating annotated tag $Tag..." -ForegroundColor Green
git tag -a $Tag -m $Message

Write-Host "==> Pushing branch and tag $Tag to origin..." -ForegroundColor Green
git push origin HEAD
git push origin $Tag

Write-Host "[DONE] Release $Tag pushed! GitHub Actions will verify, build Docker image, and publish to GHCR." -ForegroundColor Cyan
