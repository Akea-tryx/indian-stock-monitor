<div align="center">

<img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white"/>
<img src="https://img.shields.io/badge/NSE-NMDC%20%7C%20Tata%20Steel-FF6B35?style=for-the-badge"/>
<img src="https://img.shields.io/badge/Telegram-Bot%20%2B%20Alerts-26A5E4?style=for-the-badge&logo=telegram&logoColor=white"/>
<img src="https://img.shields.io/badge/AI-Claude%20Reasoning-8A4FFF?style=for-the-badge"/>
<img src="https://img.shields.io/badge/License-MIT-22C55E?style=for-the-badge"/>
<img src="https://img.shields.io/github/actions/workflow/status/YOUR_USERNAME/indian-stock-monitor/ci.yml?style=for-the-badge&label=CI"/>

<br/><br/>

# 📈 Indian Stock Monitor

**Automated technical analysis, signal generation, backtesting, and alerting for NSE-listed equities.**
Built for NMDC Ltd and Tata Steel Ltd — fully extensible to any NSE/BSE ticker.

[Quick Start](#-quick-start) · [Features](#-features) · [Architecture](#-architecture) · [Deployment](#-deployment) · [Backtesting](#-backtesting) · [Configuration](#-configuration)

</div>

---

## ⚡ Quick Start

```bash
git clone https://github.com/YOUR_USERNAME/indian-stock-monitor.git
cd indian-stock-monitor

bash setup.sh                          # creates venv, installs deps, copies .env
nano .env                              # add Telegram token + Anthropic key (optional)

python v1_monitor.py --once            # V1: instant signal check
python v2_monitor.py --once --report   # V2: full trade setup
python v3_monitor.py --backtest        # V3: run backtests
```

> **No paid API keys required for V1.** Yahoo Finance data is free. Telegram and Claude API keys unlock alerts and AI reasoning.

---

## ✨ Features

### Three production-ready versions

| | V1 — Foundation | V2 — Strategy Engine | V3 — Advanced System |
|---|---|---|---|
| **Data** | Daily OHLCV (yfinance) | Daily + intraday | Historical (3yr) |
| **Indicators** | RSI, EMA, MACD, BB, ATR, ADX | + S/R levels, breakout | + regime detection |
| **Signals** | 6-factor weighted scoring | + false-breakout filters | + regime-adaptive |
| **Risk** | Basic Buy/Sell/Hold | Entry / Stop / Target / Qty | + portfolio tracking |
| **AI** | — | Claude API reasoning | + confidence adjustment |
| **Backtest** | — | — | Bar-by-bar with real costs |
| **Optimizer** | — | — | Grid search + walk-forward |
| **Alerts** | Telegram | Rich trade setups | + portfolio hit alerts |

### Signal Engine
- **6-factor composite scoring**: RSI, MA alignment, MACD, volume spike, Bollinger Band position, ADX trend strength
- **Multi-timeframe trend**: short (EMA20 slope) / medium (EMA50 slope) / long (price vs EMA200)
- **False-breakout rejection**: 5 independent filters — volume, body size, RSI, candle color, close confirmation
- **Smart deduplication**: only sends alerts on signal changes or high-confidence re-confirmations

### Risk Management
- **Fixed-fractional position sizing**: never risks more than `MAX_RISK_PCT` (default 2%) of capital per trade
- **ATR-based stops**: 1.5× ATR below entry, overridden by nearest support when tighter
- **Dual targets**: T1 at 1.5R, T2 at nearest resistance (≥ 2R) or 3R fallback
- **Real cost model** in backtests: 0.05% slippage + ₹40 brokerage + 0.1% STT

### AI Reasoning Layer
Claude API is used to **interpret** pre-computed signals — not generate them. This prevents hallucinated prices and ensures the AI adds qualitative context: market narrative, key risk factors, confidence adjustment (±0.2).

### Market Regime Detection
7 regime classifications → adaptive strategy:

| Regime | Strategy Adjustment |
|--------|-------------------|
| Strong Uptrend | Long-only — SELL signals suppressed |
| Strong Downtrend | Defensive — BUY signals suppressed |
| Ranging | Mean-reversion — tighter S/R entries |
| High Volatility | Position size automatically halved |
| Breakout Watch | Bollinger squeeze — volume confirmation required |

---

## 🏗 Architecture

```
┌─────────────────────────────────────────────────────────┐
│                  DATA INGESTION                         │
│   Yahoo Finance (yfinance) — free, .NS NSE tickers      │
│   15-min delayed · auto-cached · splits-adjusted        │
└──────────────────────┬──────────────────────────────────┘
                       │ OHLCV DataFrame
┌──────────────────────▼──────────────────────────────────┐
│              INDICATOR ENGINE  (pandas-ta)              │
│  RSI · EMA 20/50/200 · MACD · Bollinger Bands · ATR    │
│  ADX/DI+/DI- · Stochastic · OBV · Volume MA            │
└──────────────────────┬──────────────────────────────────┘
                       │
       ┌───────────────┼───────────────┐
       ▼               ▼               ▼
  V1 Signals     S/R Detection    Trend Analysis
  (6-factor)     (pivot+cluster)  (3-timeframe)
       └───────────────┬───────────────┘
                  Strategy Engine
             (breakout · regime · filters)
                       │
                       ▼
             Risk Manager → TradeSetup
           (entry · stop · target · qty)
                       │
                       ▼
              AI Reasoning (Claude)
           (interpret · context · risks)
                       │
          ┌────────────┴────────────┐
          ▼                         ▼
    Telegram Bot              Web Dashboard
   (alerts + /commands)      (Flask API + HTML)
```

---

## 📂 Project Structure

```
indian-stock-monitor/
│
├── v1_monitor.py                  ← Run V1: basic signals + Telegram
├── v2_monitor.py                  ← Run V2: strategy engine + trade setups
├── v3_monitor.py                  ← Run V3: backtest / optimize / portfolio
│
├── config/
│   └── settings.py                ← All configuration (single source of truth)
│
├── data/
│   └── fetcher.py                 ← Yahoo Finance wrapper with caching
│
├── analysis/
│   ├── indicators.py              ← Full indicator suite (pandas-ta)
│   └── signals.py                 ← 6-factor weighted signal generator
│
├── strategies/
│   ├── support_resistance.py      ← Pivot-based S/R + strength scoring
│   └── breakout.py                ← Breakout detection + trend analysis
│
├── risk/
│   └── manager.py                 ← Position sizing, stop-loss, targets
│
├── ai/
│   ├── reasoning.py               ← Claude API signal interpretation
│   └── regime.py                  ← Market regime classifier (7 regimes)
│
├── backtesting/
│   ├── engine.py                  ← Bar-by-bar backtester (with real costs)
│   └── optimizer.py               ← Grid search + walk-forward validation
│
├── portfolio/
│   └── tracker.py                 ← JSON-persisted positions + P&L
│
├── alerts/
│   ├── telegram_bot.py            ← Alert sender (used by all versions)
│   └── telegram_command_bot.py    ← Interactive bot (/analyze, /signals …)
│
├── api/
│   └── app.py                     ← Flask REST API (8 endpoints)
│
├── dashboard/
│   └── index.html                 ← Single-file web dashboard (Chart.js)
│
├── tests/
│   ├── test_pipeline_offline.py   ← CI tests — no network needed (11 tests)
│   └── test_data.py               ← Integration tests — requires internet
│
├── utils/
│   └── logger.py                  ← Rotating file + console logger
│
├── .env.example                   ← Copy to .env and fill in your keys
├── requirements.txt
├── setup.sh                       ← One-command environment setup
└── SETUP_GUIDE.md                 ← Detailed step-by-step instructions
```

---

## 🚀 Deployment

### Option A — Telegram Command Bot

```bash
python alerts/telegram_command_bot.py
```

Available commands in Telegram:
```
/analyze NMDC        — Full analysis + exact trade levels
/analyze TATASTEEL   — Full analysis for Tata Steel
/quote NMDC          — Quick live price quote
/signals             — Summary of all watched stocks
/regime NMDC         — Current market regime + strategy bias
/portfolio           — Open positions and P&L
/help                — All commands
```

**Example `/analyze NMDC` response:**

```
🟢 BUY — NMDC Ltd
═══════════════════════════════════════
💰 Price: ₹231.45
📊 Confidence: ▓▓▓▓▓▓░░░░ 62%
🗺️ Regime: ↗️  Weak Uptrend

📈 Indicators
  RSI(14):   54.3 | ADX: 28.7 | Vol: 2.1x avg

🎯 S/R Levels
  Support:    ₹225.00 (2.8% below)
  Resistance: ₹240.00 (3.7% above)

📍 Trade Setup (BUY)
  Entry:    ₹231.45
  Stop:     ₹226.10  (-2.3%)
  Target 1: ₹239.48  (+3.5%)
  Target 2: ₹247.51  (+6.9%)
  R/R: 1:3.0 | Qty: 187 shares | Risk: ₹1,001

🤖 AI: Price consolidating above EMA50 with volume
  expansion. ADX rising above 25 confirms trend
  resumption. Watch for resistance at ₹240.
⚠️ Not financial advice.
```

### Option B — Web Dashboard

```bash
# Terminal 1: start the API
python api/app.py

# Terminal 2: open in browser
open dashboard/index.html       # macOS
xdg-open dashboard/index.html  # Linux
# Windows: double-click dashboard/index.html
```

**Dashboard tabs:**
- **Dashboard** — Live signal cards + candlestick / RSI / volume charts
- **Analysis** — Per-stock deep dive: indicators, S/R map, trade setup, AI reasoning
- **Portfolio** — Open positions with live P&L and R/R tracking
- **Backtest** — Run and visualise backtest results with key metrics

**REST API endpoints:**
```
GET  /api/health
GET  /api/watchlist
GET  /api/signals                      all stocks
GET  /api/analyze/<NMDC.NS>            deep analysis
GET  /api/quote/<NMDC.NS>              live quote
GET  /api/chart/<NMDC.NS>?days=90      OHLCV + indicators
GET  /api/portfolio
POST /api/portfolio/add
POST /api/portfolio/close
GET  /api/backtest/<NMDC.NS>?days=365
```

---

## 📊 Backtesting

```bash
python v3_monitor.py --backtest              # all watched stocks
python v3_monitor.py --backtest --ticker NMDC.NS
python v3_monitor.py --optimize              # parameter grid search
```

**Metrics reported:**

| Metric | Description |
|--------|------------|
| Total Return | Net P&L as % of starting capital |
| Win Rate | % of trades that were profitable |
| Sharpe Ratio | Annualised risk-adjusted return (√252 scaling) |
| Sortino Ratio | Like Sharpe, but only penalises downside volatility |
| Max Drawdown | Largest peak-to-trough equity decline |
| Profit Factor | Gross profit ÷ gross loss |
| Avg Hold | Average bars held per trade |

**Cost model** (applied to every trade):
- Slippage: 0.05% per side
- Brokerage: ₹20 per order (Zerodha flat-fee model)
- STT: 0.1% on the sell side

**Optimizer** grid-searches over `rsi_oversold`, `rsi_overbought`, `atr_multiplier`, and `rr_ratio`. Ranks by composite score `(0.4×Sharpe + 0.3×WinRate + 0.2×DrawdownPenalty + 0.1×ProfitFactor)`. Best parameters are then validated on held-out out-of-sample data to check for overfitting.

---

## ⚙ Configuration

Copy `.env.example` to `.env`:

```bash
# ── Telegram ─────────────────────────────────────────
TELEGRAM_BOT_TOKEN=1234567890:ABCdefGHIjklMNOpqrSTUvwxyz
TELEGRAM_CHAT_ID=123456789

# ── AI Reasoning (optional, V2+) ─────────────────────
ANTHROPIC_API_KEY=sk-ant-...

# ── Stocks ───────────────────────────────────────────
WATCH_LIST=NMDC.NS,TATASTEEL.NS

# ── Risk ─────────────────────────────────────────────
DEFAULT_CAPITAL=100000
MAX_RISK_PER_TRADE_PCT=2.0

# ── Scheduling ───────────────────────────────────────
MONITOR_INTERVAL_MINUTES=15
TIMEZONE=Asia/Kolkata
```

### Getting Telegram credentials

1. Open Telegram → search **@BotFather** → `/newbot`
2. Follow prompts → copy the API token → paste as `TELEGRAM_BOT_TOKEN`
3. Open your bot → send `/start`
4. Visit `https://api.telegram.org/bot<TOKEN>/getUpdates`
5. Find `"chat":{"id": XXXXXXX}` → paste as `TELEGRAM_CHAT_ID`

### Adding more stocks

```python
# config/settings.py
STOCK_NAMES = {
    "NMDC.NS":      "NMDC Ltd",
    "TATASTEEL.NS": "Tata Steel Ltd",
    "RELIANCE.NS":  "Reliance Industries",   # add here
    "INFY.NS":      "Infosys Ltd",
}
```

```bash
# .env
WATCH_LIST=NMDC.NS,TATASTEEL.NS,RELIANCE.NS,INFY.NS
```

---

## 🧪 Tests

```bash
# Offline CI tests — 11 tests, no internet or API keys needed
python tests/test_pipeline_offline.py

# Full integration tests — requires internet (yfinance)
python tests/test_data.py
```

CI runs automatically on every push via **GitHub Actions** (`.github/workflows/ci.yml`) against Python 3.10, 3.11, and 3.12.

---

## ⚠ Limitations

| Limitation | Impact | Workaround |
|-----------|--------|------------|
| yfinance ~15-min delay | Intraday signals lag | Use NSE live API for real-time |
| No tick data | Can't scalp intraday | Suitable for swing/positional trading |
| Bar-close execution in backtester | Slight optimism vs real fills | Use limit orders in live trading |
| Short selling = F&O only | SELL signals need futures/options | For delivery accounts, treat SELL as "exit long" |

---

## 🤝 Contributing

1. Fork → create branch `git checkout -b feature/your-feature`
2. Make changes + add tests in `tests/test_pipeline_offline.py`
3. Run `python tests/test_pipeline_offline.py` — all must pass
4. Open a pull request with a clear description

**Ideas welcome:**
- RSI divergence detection
- VWAP and VWAP bands
- Nifty 50 correlation filter
- WhatsApp / email alert channel
- PostgreSQL backend for portfolio
- Docker / docker-compose deployment

---

## 📜 License

MIT — see [LICENSE](LICENSE).

> **Disclaimer**: Educational and informational purposes only. Not financial advice. All trading involves substantial risk of loss. Past backtest performance does not guarantee future results.

---

<div align="center">
<sub>Python · pandas-ta · yfinance · Claude AI · Flask · Telegram Bot API</sub>
</div>
