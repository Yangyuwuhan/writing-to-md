@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" scripts\studio.py --open %*
) else (
  python scripts\studio.py --open %*
)
if errorlevel 1 pause
