param([switch]$ImagesOnly)
$ErrorActionPreference = "Stop"
Push-Location $PSScriptRoot
try {
    if (-not (Test-Path ".venv\Scripts\python.exe")) {
        python -m venv .venv
        if ($LASTEXITCODE) { throw "venv creation failed" }
    }
    $deps = @("-r", "requirements.txt")
    if ($ImagesOnly) { $deps = @("pillow>=10.0") }
    .venv\Scripts\python.exe -m pip install @deps
    if ($LASTEXITCODE) { throw "dependency installation failed" }
    Write-Host "ok: .venv\Scripts\python.exe"
} finally { Pop-Location }
