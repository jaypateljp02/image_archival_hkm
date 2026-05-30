@echo off
TITLE HDA Image Intelligence System Launcher
COLOR 0B

echo ============================================================
echo   HDA Image Intelligence System - Unified Launcher
echo ============================================================
echo.

:: Ensure node_modules exists
if not exist "%~dp0frontend\node_modules\" (
    echo [*] Frontend dependencies missing. Installing...
    cd /d "%~dp0frontend"
    call npm.cmd install
    cd /d "%~dp0"
)

echo [1/2] Launching Backend Server (FastAPI)...
start "HDA Backend" powershell -NoExit -ExecutionPolicy Bypass -Command "Set-Location '%~dp0backend'; $env:PYTHONPATH='.'; .\venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8080"

echo [2/2] Launching Frontend Server (Vite Preview)...
start "HDA Frontend" powershell -NoExit -ExecutionPolicy Bypass -Command "Set-Location '%~dp0frontend'; npm.cmd run preview"

echo.
echo ------------------------------------------------------------
echo All services are starting in separate windows.
echo - Backend API: http://127.0.0.1:8080
echo - Frontend UI: http://127.0.0.1:3010
echo ------------------------------------------------------------
echo.
echo Note: It may take up to a minute for the AI models to load on the backend.
echo Press any key to close this launcher (servers will keep running in their own windows).
pause > nul
