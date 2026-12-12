@echo off
title RUTE Trade Scanner (Wi-Fi / phone access)
cd /d "%~dp0"
if not exist "venv\Scripts\python.exe" (
    echo [!] Python environment not found. Run start_scanner.bat first for setup steps.
    pause
    exit /b 1
)
echo ===================================================================
echo   Starting RUTE Trade Scanner with phone access on your Wi-Fi.
echo   Everyone on this Wi-Fi can reach the login page, so use a strong
echo   password. Create the admin account on this laptop first
echo   (http://localhost:8080). The connection is not encrypted (http), so
echo   only use this on a network you trust, such as your home Wi-Fi.
echo ===================================================================
venv\Scripts\python.exe server.py
pause
