@echo off
title Manual Install - Indian Stock Monitor
color 0B
cls

echo.
echo  ============================================
echo    MANUAL INSTALL - Step by step
echo  ============================================
echo.
echo  This installs each package one at a time.
echo  You can see exactly which one fails.
echo.

call venv\Scripts\activate.bat 2>nul
if %errorlevel% neq 0 (
    echo Creating virtual environment first...
    python -m venv venv
    call venv\Scripts\activate.bat
)

python -m pip install --upgrade pip

echo.
echo Installing numpy...
pip install numpy==1.26.4 --only-binary :all:

echo.
echo Installing pandas...
pip install pandas==2.1.4 --only-binary :all:

echo.
echo Installing yfinance...
pip install yfinance==0.2.40

echo.
echo Installing flask...
pip install flask==3.0.3 flask-cors==4.0.1

echo.
echo Installing other packages...
pip install requests python-dotenv pytz schedule anthropic

echo.
echo Installing pandas-ta...
pip install pandas-ta --no-build-isolation

echo.
echo Installing telegram bot...
pip install "python-telegram-bot==20.7"

echo.
echo ============================================
echo  Testing installation...
echo ============================================
python -c "
try:
    import pandas
    print('[OK] pandas', pandas.__version__)
except Exception as e:
    print('[FAIL] pandas:', e)

try:
    import numpy
    print('[OK] numpy', numpy.__version__)
except Exception as e:
    print('[FAIL] numpy:', e)

try:
    import flask
    print('[OK] flask', flask.__version__)
except Exception as e:
    print('[FAIL] flask:', e)

try:
    import yfinance
    print('[OK] yfinance', yfinance.__version__)
except Exception as e:
    print('[FAIL] yfinance:', e)

try:
    import pandas_ta
    print('[OK] pandas_ta')
except Exception as e:
    print('[FAIL] pandas_ta:', e)
"

echo.
echo If all show [OK] - run START_HERE_WINDOWS.bat now.
echo If any show [FAIL] - copy that error and share it.
echo.
pause
