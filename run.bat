@echo off
REM ============================================================
REM  PayNudge - one-click setup and start for Windows
REM  Double-click this file. The first run takes a few minutes.
REM ============================================================
setlocal
cd /d "%~dp0"
title PayNudge
echo.
echo ===== PayNudge: setting up and starting =====
echo.

REM ---- 1. Find Python (the "py" launcher first; "python" can be a Microsoft Store shortcut that does nothing)
set "PY="
py -3 --version >nul 2>&1 && set "PY=py -3"
if not defined PY (
    python --version >nul 2>&1 && set "PY=python"
)
if not defined PY (
    echo [X] Python was not found on this computer.
    echo     Download Python 3.12 or newer from: https://www.python.org/downloads/windows/
    echo     In the installer, TICK "Add python.exe to PATH", then double-click run.bat again.
    echo.
    pause
    exit /b 1
)
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)"
if errorlevel 1 (
    echo [X] Your Python is too old. PayNudge needs Python 3.11 or newer.
    echo     Download it from: https://www.python.org/downloads/windows/
    pause
    exit /b 1
)
for /f "delims=" %%v in ('%PY% --version') do echo [OK] Found %%v

REM ---- 2. Create a private "virtual environment" for PayNudge's packages
if not exist ".venv\Scripts\python.exe" (
    echo [..] Creating the virtual environment in .venv ...
    %PY% -m venv .venv
    if errorlevel 1 (
        echo [X] Could not create the virtual environment.
        pause
        exit /b 1
    )
)
set "VPY=.venv\Scripts\python.exe"

REM ---- 3. Install the packages (fast after the first time)
echo [..] Installing / checking packages. First time: 2-5 minutes, please wait...
"%VPY%" -m pip install --disable-pip-version-check -q -r requirements.txt
if errorlevel 1 (
    echo [X] Package installation failed. Check your internet connection and run again.
    echo     See "Troubleshooting" in HOW_TO_RUN.md.
    pause
    exit /b 1
)
echo [OK] Packages ready

REM ---- 4. Create .env (your private settings file) if it does not exist
if not exist ".env" (
    copy ".env.example" ".env" >nul
    echo [OK] Created .env from .env.example. Open it in Notepad to add your keys - see HOW_TO_RUN.md.
)

REM ---- 5. Check the keys (never prints them). Exit code 2 = live key found: stop.
"%VPY%" check_setup.py
if errorlevel 2 (
    pause
    exit /b 2
)

REM ---- 6. Start the app and open the browser
echo [..] Starting PayNudge at http://localhost:8501  (keep this window open; close it to stop the app)
start "" cmd /c "timeout /t 6 /nobreak >nul & start http://localhost:8501"
"%VPY%" -m streamlit run app\streamlit_app.py --server.port 8501 --server.headless true --browser.gatherUsageStats false
echo.
echo PayNudge has stopped.
pause
