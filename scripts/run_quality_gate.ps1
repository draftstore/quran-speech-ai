$ErrorActionPreference = "Stop"
Set-Location -Path "D:\QuranAI"

if (Test-Path ".venv\Scripts\Activate.ps1") {
    . .\.venv\Scripts\Activate.ps1
}

ruff check .
pytest -q
