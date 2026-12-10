@echo off
REM GreenRay one-click launcher (development build, no installer).
REM Usage: run_greenray.bat [--camera 1] [--image path\to\photo.png]
cd /d "%~dp0"
if not exist venv\Scripts\python.exe (
  echo venv not found. Run: powershell -ExecutionPolicy Bypass -File setup.ps1
  pause
  exit /b 1
)
venv\Scripts\python.exe -m greenray.app %*
if errorlevel 1 pause
