@echo off
cd /d "%~dp0"
if not exist "%~dp0venv\Scripts\python.exe" (
    echo [ERROR] Project virtual environment was not found:
    echo %~dp0venv\Scripts\python.exe
    pause
    exit /b 1
)
"%~dp0venv\Scripts\python.exe" "%~dp0app.py" 8000
if errorlevel 1 pause
