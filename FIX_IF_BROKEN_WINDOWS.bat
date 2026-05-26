@echo off
title Fix - Indian Stock Monitor
color 0E
cls

echo.
echo  ============================================
echo    FIX SCRIPT - Indian Stock Monitor
echo  ============================================
echo.
echo  This script fixes common Windows install errors.
echo  Run this if START_HERE_WINDOWS.bat had errors.
echo.
pause

REM ---- Delete broken venv ----
echo.
echo  [1/5] Removing old broken environment...
if exist "venv\" rmdir /s /q venv
echo  Done.

REM ---- Make fresh venv ----
echo  [2/5] Creating new environment...
python -m venv venv
call venv\Scripts\activate.bat
echo  Done.

REM ---- Upgrade pip ----
echo  [3/5] Upgrading pip...
python -m pip install --upgrade pip --quiet
echo  Done.

REM ---- Install pre-built wheels only ----
echo  [4/5] Installing packages (pre-built only, no compiling)...
echo  This takes 3-5 minutes...

python -m pip install --only-binary :all: pandas==2.1.4 numpy==1.26.4 scipy==1.11.4
python -m pip install --only-binary :all: yfinance requests flask pytz python-dotenv
python -m pip install schedule anthropic pandas-ta --no-build-isolation
python -m pip install "python-telegram-bot==20.7"

echo  Done.

REM ---- Test ----
echo  [5/5] Testing...
python -c "import pandas, numpy, flask, yfinance; print('[OK] All core packages working')"
if %errorlevel% neq 0 (
    echo.
    echo  [FAIL] Still broken. Try this:
    echo  1. Uninstall Python completely from Control Panel
    echo  2. Download Python 3.11.9 from python.org (NOT 3.12 or 3.13)
    echo  3. Install it, tick "Add Python to PATH"
    echo  4. Run this FIX script again
) else (
    echo.
    echo  ============================================
    echo   FIX SUCCESSFUL!
    echo   Now run START_HERE_WINDOWS.bat
    echo  ============================================
)

echo.
pause
