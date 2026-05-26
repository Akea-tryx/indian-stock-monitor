# Indian Stock Monitor — Complete Setup Guide

## Quick Start (3 commands)

```bash
git clone <repo> indian_stock_monitor && cd indian_stock_monitor
bash setup.sh
python v1_monitor.py --once
```

---

## Step-by-Step Setup

### 1. Environment
```bash
python3 -m venv venv
source venv/bin/activate        # Linux/Mac
# venv\Scripts\activate         # Windows
pip install -r requirements.txt
cp .env.example .env
```

### 2. Configure .env
```bash
# Minimum for V1 (no Telegram = console-only mode):
# Leave TELEGRAM tokens blank to run without alerts

# For Telegram alerts:
TELEGRAM_BOT_TOKEN=1234567890:ABCdefGHIjklMNOpqrSTUvwxyz
TELEGRAM_CHAT_ID=123456789

# For AI reasoning (V2+):
ANTHROPIC_API_KEY=sk-ant-...

# Capital and risk:
DEFAULT_CAPITAL=100000
MAX_RISK_PER_TRADE_PCT=2.0
```

### 3. Get Telegram credentials
```
1. Open Telegram → search @BotFather
2. Send: /newbot
3. Follow prompts → copy the API token → set as TELEGRAM_BOT_TOKEN
4. Open your new bot → send /start
5. Visit: https://api.telegram.org/bot<TOKEN>/getUpdates
6. Find "chat":{"id": XXXXXX} → set as TELEGRAM_CHAT_ID
```

---

## Running Each Version

### Version 1 — Basic Monitor
```bash
# Single scan (test mode)
python v1_monitor.py --once

# Continuous monitoring (market hours only)
python v1_monitor.py

# Continuous, run 24/7
python v1_monitor.py --all-hours

# Single stock
python v1_monitor.py --ticker NMDC.NS --once
```

**Example Output:**
```
════════════════════════════════════════════════════════════
  SCAN SUMMARY — 2026-04-27 10:30 IST
════════════════════════════════════════════════════════════
  🟢 NMDC Ltd              ₹  231.45 │ BUY  │ ▓▓▓▓▓▓░░░░ 60%
  🟡 Tata Steel Ltd        ₹  156.80 │ HOLD │ ▓▓▓░░░░░░░ 30%
════════════════════════════════════════════════════════════
```

---

### Version 2 — Strategy Engine
```bash
# Single scan with detailed report
python v2_monitor.py --once --report

# Continuous monitoring
python v2_monitor.py

# With custom capital
python v2_monitor.py --capital 200000
```

**Example Telegram Alert:**
```
🟢 BUY — NMDC Ltd
═══════════════════════════════════════
💰 Price: ₹231.45
📊 Confidence: ▓▓▓▓▓▓░░░░ 62%
🗺️ Regime: ↗️  Weak Uptrend

📈 Trend: uptrend / uptrend / uptrend
🎯 S/R Levels
  Support:    ₹225.00 (2.8% below)
  Resistance: ₹240.00 (3.7% above)

📍 Trade Levels
  Entry:    ₹231.45
  Stop:     ₹226.10 (-2.3%)
  Target 1: ₹239.48 (+3.5%)
  Target 2: ₹247.51 (+6.9%)
  R/R:      1:3.0
  Qty:      187 shares
  Risk:     ₹1,001

🤖 AI Analysis
  Price is breaking above a key EMA cluster with volume confirmation...
⚠️ Not financial advice.
```

---

### Version 3 — Advanced System
```bash
# Continuous monitoring with regime-adaptive strategy
python v3_monitor.py

# Run backtests on all watched stocks
python v3_monitor.py --backtest

# Run parameter optimization
python v3_monitor.py --optimize

# Show portfolio summary
python v3_monitor.py --portfolio

# Single ticker backtest
python v3_monitor.py --backtest --ticker NMDC.NS
```

**Example Backtest Output:**
```
════════════════════════════════════════════════════════════
  BACKTEST RESULTS: NMDC.NS | V3_MultiFactor
  Period: 2023-01-02 → 2026-04-27
════════════════════════════════════════════════════════════
  Capital:        ₹     100,000  →  ₹     138,420.55
  Total Return:         +38.42%
  Total Trades:              47
  Win Rate:              57.4%
  Profit Factor:           1.87
  ────────────────────────────────────────────────────────
  Sharpe Ratio:            1.234
  Sortino Ratio:           1.891
  Max Drawdown:          -14.32%
  ────────────────────────────────────────────────────────
  Avg Win:          ₹   3,240.00
  Avg Loss:         ₹  -1,710.00
  Best Trade:       ₹   8,920.00
  Worst Trade:      ₹  -2,890.00
  Avg Hold:             8.3 bars
════════════════════════════════════════════════════════════
```

---

## Deployment Options

### Option A — Telegram Command Bot
```bash
# Start the interactive bot
python alerts/telegram_command_bot.py

# Available commands in Telegram:
/start              — Welcome message
/analyze NMDC       — Full analysis + trade setup
/analyze TATASTEEL  — Full analysis for Tata Steel
/quote NMDC         — Quick price quote
/signals            — All signals summary
/regime NMDC        — Market regime detection
/portfolio          — Portfolio P&L
/help               — Command list
```

### Option B — Web Dashboard
```bash
# Terminal 1: Start the API backend
python api/app.py

# Terminal 2: Open dashboard
open dashboard/index.html    # Mac
xdg-open dashboard/index.html  # Linux
# Or just double-click dashboard/index.html in your file manager

# API endpoints (for custom integration):
GET  /api/health
GET  /api/signals               # all stocks
GET  /api/analyze/NMDC.NS       # deep analysis
GET  /api/quote/NMDC.NS         # live quote
GET  /api/chart/NMDC.NS?days=90 # chart data
GET  /api/portfolio             # portfolio
POST /api/portfolio/add         # add position
POST /api/portfolio/close       # close position
GET  /api/backtest/NMDC.NS      # run backtest
```

---

## Adding New Stocks

Edit `.env`:
```
WATCH_LIST=NMDC.NS,TATASTEEL.NS,RELIANCE.NS,INFY.NS
```

Edit `config/settings.py`:
```python
STOCK_NAMES: dict[str, str] = {
    "NMDC.NS": "NMDC Ltd",
    "TATASTEEL.NS": "Tata Steel Ltd",
    "RELIANCE.NS": "Reliance Industries",
    "INFY.NS": "Infosys Ltd",
}
```

---

## File Structure
```
indian_stock_monitor/
├── config/
│   └── settings.py          # All configuration
├── data/
│   └── fetcher.py           # Yahoo Finance data fetcher
├── analysis/
│   ├── indicators.py        # RSI, MACD, BB, ATR, etc.
│   └── signals.py           # Buy/Sell/Hold signal engine
├── strategies/
│   ├── support_resistance.py # S/R level detection
│   └── breakout.py          # Breakout + trend analysis
├── risk/
│   └── manager.py           # Position sizing + stop/target
├── ai/
│   ├── reasoning.py         # Claude API reasoning layer
│   └── regime.py            # Market regime detection
├── backtesting/
│   ├── engine.py            # Bar-by-bar backtester
│   └── optimizer.py         # Grid-search optimizer
├── portfolio/
│   └── tracker.py           # Position + P&L tracker
├── alerts/
│   ├── telegram_bot.py      # Alert sender
│   └── telegram_command_bot.py  # Interactive bot
├── api/
│   └── app.py               # Flask REST API
├── dashboard/
│   └── index.html           # Web dashboard
├── tests/
│   └── test_data.py         # Integration tests
├── v1_monitor.py            # Version 1 runner
├── v2_monitor.py            # Version 2 runner
├── v3_monitor.py            # Version 3 runner
├── requirements.txt
├── .env.example
└── setup.sh
```

---

## Known Limitations

| Limitation | Impact | Workaround |
|------------|--------|------------|
| yfinance 15-min delay | Intraday signals are ~15 mins stale | Use NSE live API for real-time |
| No tick data | Can't do intraday scalping | Swing/positional trading only |
| Backtester uses end-of-bar execution | Slight lookahead on exact entry | Use limit orders in real trading |
| Synthetic test data = low signals | Backtest needs real NSE data | Run after setting up yfinance access |
| Short selling = F&O only | SELL signals require futures/options | For delivery, only BUY signals apply |

---

## Troubleshooting

**yfinance returns empty data:**
```
# NSE tickers require .NS suffix
# Works: NMDC.NS, TATASTEEL.NS, RELIANCE.NS
# Fails: NMDC, TATASTEEL (no exchange suffix)
```

**Telegram bot not receiving messages:**
```bash
# Verify bot token
curl https://api.telegram.org/bot<TOKEN>/getMe

# Verify chat ID
curl https://api.telegram.org/bot<TOKEN>/getUpdates
```

**Low signal confidence:**
```
# Normal during sideways markets (ADX < 20)
# Signals require confluence of 6 indicators
# Real NSE data generates stronger signals than synthetic data
```

**Flask API CORS error:**
```python
# In api/app.py — CORS is already enabled for all origins
# If still blocked, check browser console and ensure API is on port 5000
```
