@echo off
title RUTE Trade Scanner and Strategy Tester
cd /d "%~dp0"
if not exist "venv\Scripts\python.exe" (
    echo [!] Python environment not found. First-time setup:
    echo     python -m venv venv
    echo     venv\Scripts\python.exe -m pip install -r requirements.txt
    pause
    exit /b 1
)
echo ===================================================================
echo   Starting RUTE Trade Scanner (this laptop only)
echo   Open: http://localhost:8080
echo   For phone access on your Wi-Fi, use start_scanner_phone.bat
echo ===================================================================
venv\Scripts\python.exe -m uvicorn server:app --host 127.0.0.1 --port 8080
pause
