param(
  [Parameter(Mandatory=$true)]
  [string]$Message
)
$ErrorActionPreference = "Stop"
$stagedEnv = git status --porcelain | Select-String -Pattern "\.env($|\.)" | Select-String -NotMatch "\.env\.example"
if ($stagedEnv) { Write-Host "BLOCKED: .env detected!" -ForegroundColor Red; exit 1 }

Push-Location D:\QuranAI\backend; npx tsc --noEmit; if ($LASTEXITCODE -ne 0) { Pop-Location; exit 1 }; Pop-Location
Push-Location D:\QuranAI\frontend; npx tsc --noEmit; if ($LASTEXITCODE -ne 0) { Pop-Location; exit 1 }; Pop-Location

git add backend frontend .gitignore .github ship-web.ps1
git commit -m "$Message"
git push origin main
Write-Host "SHIPPED WEB CLEANLY TO GITHUB!" -ForegroundColor Green