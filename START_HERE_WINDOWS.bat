@echo off
title Indian Stock Monitor
color 0A
cls

echo.
echo  ============================================
echo    INDIAN STOCK MONITOR - STARTING UP
echo  ============================================
echo.

REM -------------------------------------------------------
REM STEP 1: Check Python
REM -------------------------------------------------------
python --version >nul 2>&1
if %errorlevel% neq 0 (
    color 0C
    echo  [ERROR] Python not found!
    echo.
    echo  Do this:
    echo  1. Go to https://www.python.org/downloads/
    echo  2. Download Python 3.11
    echo  3. Run the installer
    echo  4. On the FIRST screen tick "Add Python to PATH"
    echo  5. Run this file again
    echo.
    pause
    exit /b 1
)

for /f "tokens=2" %%v in ('python --version 2^>^&1') do set PYVER=%%v
echo  [OK] Python %PYVER% found
echo.

REM -------------------------------------------------------
REM STEP 2: Remove broken venv if it exists, make a fresh one
REM -------------------------------------------------------
if exist "venv\" (
    echo  [INFO] Removing old broken environment...
    rmdir /s /q venv
)

echo  [SETUP] Creating clean environment...
python -m venv venv
if %errorlevel% neq 0 (
    color 0C
    echo.
    echo  [ERROR] Could not create virtual environment.
    echo  Try running Command Prompt as Administrator.
    pause
    exit /b 1
)
echo  [OK] Environment created
echo.

REM -------------------------------------------------------
REM STEP 3: Activate it
REM -------------------------------------------------------
call venv\Scripts\activate.bat
echo  [OK] Environment activated
echo.

REM -------------------------------------------------------
REM STEP 4: Upgrade pip silently
REM -------------------------------------------------------
echo  [SETUP] Upgrading pip...
python -m pip install --upgrade pip --quiet
echo  [OK] pip ready
echo.

REM -------------------------------------------------------
REM STEP 5: Install packages using pre-built wheels only
REM         --only-binary :all: tells pip to NEVER compile,
REM         only download ready-made .whl files = no errors
REM -------------------------------------------------------
echo  [SETUP] Installing packages (this takes 3-5 min)...
echo  Please wait - do not close this window.
echo.

python -m pip install --only-binary :all: ^
    pandas==2.1.4 ^
    numpy==1.26.4 ^
    scipy==1.11.4 ^
    --quiet

if %errorlevel% neq 0 (
    color 0C
    echo.
    echo  [ERROR] Failed installing pandas/numpy.
    echo.
    echo  SOLUTION: Your Python version may not have pre-built wheels.
    echo  Please install Python 3.11.9 from python.org (not 3.12 or 3.13)
    echo  and run this file again.
    echo.
    pause
    exit /b 1
)

python -m pip install --only-binary :all: ^
    yfinance==0.2.40 ^
    requests==2.32.3 ^
    flask==3.0.3 ^
    flask-cors==4.0.1 ^
    pytz==2024.1 ^
    --quiet

python -m pip install --only-binary :all: ^
    python-dotenv==1.0.1 ^
    schedule==1.2.2 ^
    anthropic==0.28.1 ^
    --quiet

REM pandas-ta needs special handling - install without build
python -m pip install pandas-ta --quiet --no-build-isolation

REM python-telegram-bot
python -m pip install "python-telegram-bot==20.7" --quiet

echo.
echo  [OK] All packages installed successfully
echo.

REM -------------------------------------------------------
REM STEP 6: Quick check - make sure pandas loads
REM -------------------------------------------------------
python -c "import pandas; import flask; print('CHECK OK')" >nul 2>&1
if %errorlevel% neq 0 (
    color 0C
    echo  [ERROR] Package check failed.
    echo  Something did not install correctly.
    echo.
    echo  Try this manually:
    echo    venv\Scripts\activate
    echo    pip install pandas==2.1.4 --only-binary :all:
    echo.
    pause
    exit /b 1
)
echo  [OK] Package check passed
echo.

REM -------------------------------------------------------
REM STEP 7: Create .env if missing
REM -------------------------------------------------------
if not exist ".env" (
    copy .env.example .env >nul 2>&1
    echo  [OK] Settings file .env created
    echo  You can open .env in Notepad to add your Telegram token later
    echo.
)

REM -------------------------------------------------------
REM STEP 8: Start the server
REM -------------------------------------------------------
echo  ============================================
echo   Starting server on http://localhost:5000
echo   Opening your browser dashboard...
echo.
echo   KEEP THIS WINDOW OPEN.
echo   Close it only when you are done.
echo  ============================================
echo.

REM Start server in background, open browser after 5 sec
start /B python api/app.py 2>logs\server_error.log
timeout /t 5 /nobreak >nul
start "" "dashboard\index.html"

echo  [RUNNING] Dashboard should be open in your browser now.
echo.
echo  If the browser shows "API Offline" - wait 10 seconds and refresh.
echo.
echo  COMMANDS (open a new Command Prompt to use these):
echo    Run signals:   python v2_monitor.py --once --all-hours
echo    Run backtest:  python v3_monitor.py --backtest --all-hours
echo    Telegram bot:  python alerts\telegram_command_bot.py
echo.
echo  Press Ctrl+C to stop.
echo.

REM Keep alive - run server in foreground too so window stays open
python api/app.py

pause
