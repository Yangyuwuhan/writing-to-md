$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (-not (Test-Path ".venv\Scripts\python.exe")) { python -m venv .venv }
.venv\Scripts\pip install -r requirements.txt
Write-Host "ok: .venv\Scripts\python.exe"
