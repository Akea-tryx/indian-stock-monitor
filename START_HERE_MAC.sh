#!/bin/bash
clear

echo ""
echo " ============================================"
echo "   INDIAN STOCK MONITOR - STARTING UP"
echo " ============================================"
echo ""

# ---- STEP 1: Check Python ----
if ! command -v python3 &>/dev/null; then
    echo " [ERROR] Python3 not found!"
    echo ""
    echo " Install it:"
    echo " Mac:   brew install python3"
    echo "        (If you don't have brew: /bin/bash -c \"\$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)\")"
    echo " Linux: sudo apt install python3 python3-pip python3-venv"
    echo ""
    exit 1
fi

echo " [OK] Python found: $(python3 --version)"
echo ""

# ---- STEP 2: Create venv if needed ----
if [ ! -d "venv" ]; then
    echo " [SETUP] First time setup - installing packages..."
    echo " This takes 2-5 minutes. Please wait."
    echo ""
    python3 -m venv venv
    source venv/bin/activate
    pip install -r requirements.txt --quiet
    echo ""
    echo " [OK] All packages installed"
else
    source venv/bin/activate
    echo " [OK] Environment ready"
fi

echo ""

# ---- STEP 3: Copy .env if needed ----
if [ ! -f ".env" ]; then
    cp .env.example .env
    echo " [NOTE] Created .env settings file"
    echo " You can add your Telegram token to .env later"
    echo " System works without it - signals show in browser"
    echo ""
fi

# ---- STEP 4: Start server + open browser ----
echo " [STARTING] Backend server..."
echo ""
echo " ============================================"
echo "  Server is running!"
echo "  Opening dashboard in your browser now..."
echo ""
echo "  KEEP THIS TERMINAL OPEN."
echo "  Press Ctrl+C when you are done."
echo " ============================================"
echo ""

# Start API server in background
python3 api/app.py &
SERVER_PID=$!

# Wait for it to start
sleep 4

# Open dashboard
if [[ "$OSTYPE" == "darwin"* ]]; then
    open dashboard/index.html
else
    xdg-open dashboard/index.html 2>/dev/null || \
    sensible-browser dashboard/index.html 2>/dev/null
fi

echo " Dashboard opened in your browser!"
echo ""
echo " WHAT TO DO NOW:"
echo " - The browser shows your stock signals"
echo " - WATCHLIST tab: add/remove stocks"
echo " - ANALYSIS tab: full details for any stock"
echo " - BACKTEST tab: test the strategy historically"
echo ""
echo " Press Ctrl+C to stop."
echo ""

# Keep alive
wait $SERVER_PID
