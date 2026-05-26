#!/usr/bin/env bash
# ================================================================
# Indian Stock Monitor — Setup Script
# Run this once to set up the full environment
# Usage: bash setup.sh
# ================================================================

set -e

echo ""
echo "╔══════════════════════════════════════════════════════════╗"
echo "║        Indian Stock Monitor — Setup Script               ║"
echo "╚══════════════════════════════════════════════════════════╝"
echo ""

# ── Python version check ──────────────────────────────────────
echo "► Checking Python version..."
python3 --version || { echo "ERROR: Python 3.10+ required"; exit 1; }

PYTHON_VER=$(python3 -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
PYTHON_MAJOR=$(echo $PYTHON_VER | cut -d. -f1)
PYTHON_MINOR=$(echo $PYTHON_VER | cut -d. -f2)

if [ "$PYTHON_MAJOR" -lt 3 ] || ([ "$PYTHON_MAJOR" -eq 3 ] && [ "$PYTHON_MINOR" -lt 10 ]); then
  echo "ERROR: Python 3.10+ required (found $PYTHON_VER)"
  exit 1
fi
echo "  ✓ Python $PYTHON_VER"

# ── Virtual environment ───────────────────────────────────────
echo ""
echo "► Creating virtual environment..."
python3 -m venv venv
echo "  ✓ venv created"

# Activate
source venv/bin/activate 2>/dev/null || . venv/Scripts/activate 2>/dev/null || true

# ── Install dependencies ──────────────────────────────────────
echo ""
echo "► Installing Python packages..."
pip install --upgrade pip --quiet
pip install -r requirements.txt --quiet
echo "  ✓ All packages installed"

# ── Create required directories ───────────────────────────────
echo ""
echo "► Creating directory structure..."
mkdir -p logs
touch logs/.gitkeep
echo "  ✓ Directories ready"

# ── Environment file ──────────────────────────────────────────
echo ""
if [ ! -f ".env" ]; then
  echo "► Creating .env from template..."
  cp .env.example .env
  echo "  ✓ .env created"
  echo ""
  echo "  ┌─────────────────────────────────────────────────────┐"
  echo "  │  ACTION REQUIRED: Edit .env and fill in:            │"
  echo "  │                                                      │"
  echo "  │  1. TELEGRAM_BOT_TOKEN  (from @BotFather)           │"
  echo "  │  2. TELEGRAM_CHAT_ID    (your chat ID)              │"
  echo "  │  3. ANTHROPIC_API_KEY   (for AI reasoning)          │"
  echo "  └─────────────────────────────────────────────────────┘"
else
  echo "  ✓ .env already exists (skipping)"
fi

# ── Quick import test ─────────────────────────────────────────
echo ""
echo "► Running import verification..."
python3 -c "
import sys
errors = []
packages = [
    ('yfinance', 'yfinance'),
    ('pandas', 'pandas'),
    ('numpy', 'numpy'),
    ('pandas_ta', 'pandas-ta'),
    ('requests', 'requests'),
    ('flask', 'flask'),
    ('flask_cors', 'flask-cors'),
    ('schedule', 'schedule'),
    ('pytz', 'pytz'),
    ('dotenv', 'python-dotenv'),
]
for mod, pkg in packages:
    try:
        __import__(mod)
        print(f'  ✓ {pkg}')
    except ImportError:
        print(f'  ✗ {pkg} MISSING')
        errors.append(pkg)

if errors:
    print(f'\nMissing packages: {errors}')
    print('Run: pip install ' + ' '.join(errors))
    sys.exit(1)
else:
    print('  ✓ All required packages available')
"

echo ""
echo "╔══════════════════════════════════════════════════════════╗"
echo "║                   SETUP COMPLETE ✓                       ║"
echo "╠══════════════════════════════════════════════════════════╣"
echo "║                                                          ║"
echo "║  NEXT STEPS:                                             ║"
echo "║                                                          ║"
echo "║  1. Edit .env with your API keys                        ║"
echo "║                                                          ║"
echo "║  2. Test data fetch:                                     ║"
echo "║     python tests/test_data.py                           ║"
echo "║                                                          ║"
echo "║  VERSION 1 — Basic Monitor:                             ║"
echo "║     python v1_monitor.py --once                         ║"
echo "║     python v1_monitor.py                # continuous    ║"
echo "║                                                          ║"
echo "║  VERSION 2 — Strategy Engine:                           ║"
echo "║     python v2_monitor.py --once --report                ║"
echo "║     python v2_monitor.py                # continuous    ║"
echo "║                                                          ║"
echo "║  VERSION 3 — Advanced System:                           ║"
echo "║     python v3_monitor.py --backtest                     ║"
echo "║     python v3_monitor.py --optimize                     ║"
echo "║     python v3_monitor.py                # continuous    ║"
echo "║                                                          ║"
echo "║  DEPLOYMENT A — Telegram Bot:                           ║"
echo "║     python alerts/telegram_command_bot.py               ║"
echo "║                                                          ║"
echo "║  DEPLOYMENT B — Web Dashboard:                          ║"
echo "║     python api/app.py          # start API              ║"
echo "║     open dashboard/index.html  # open browser           ║"
echo "║                                                          ║"
echo "╚══════════════════════════════════════════════════════════╝"
echo ""
