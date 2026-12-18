$ErrorActionPreference = "Stop"
Set-Location D:\QuranAI
$env:PYTHONPATH = "."
.\venv\Scripts\python.exe .\scripts\ingest_and_eval_tier2.py @args
