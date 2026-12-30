@echo off
chcp 65001 > nul
title AudioShare
cd /d "%~dp0"
where python > nul 2>&1
if errorlevel 1 (
    echo [AudioShare] Python not found in PATH. Install Python 3.10+ or run AudioShare.exe from Releases.
    pause
    exit /b 1
)
python main.py %*
if errorlevel 1 (
    echo.
    echo [AudioShare] Application exited with an error.
    pause
)
