@echo off
REM Start Flask with the project virtualenv (fixes "AI dependencies failed" when global Python has wrong protobuf/TF).
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Missing .venv. Create it with: python -m venv .venv
  echo Then: .venv\Scripts\pip install -r requirements.txt
  exit /b 1
)
".venv\Scripts\python.exe" app.py
