@echo off
setlocal
cd /d "%~dp0" || exit /b 1
where py >nul 2>&1
if errorlevel 1 (
    python -I launch.py %*
) else (
    py -3.12 -I launch.py %*
)
if errorlevel 1 (
    echo Check that Python 3.12 is installed and the folder is fully extracted.
    pause
    exit /b 1
)
