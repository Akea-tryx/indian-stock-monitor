# Changelog

All notable changes to this project will be documented here.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).

---

## [3.0.0] — 2026-04-27

### Added
- **V3 Monitor** (`v3_monitor.py`) — full advanced system
- Bar-by-bar backtesting engine with slippage, brokerage, and STT cost model
- Strategy optimizer — grid search over RSI thresholds, ATR multiplier, R/R ratio
- Walk-forward validation to detect overfitting
- Portfolio tracker with JSON persistence, unrealized P&L, stop/target alerts
- Market regime detector — 7 regimes with adaptive strategy adjustments
- `--backtest`, `--optimize`, `--portfolio` CLI flags for V3
- Offline CI test suite (`tests/test_pipeline_offline.py`) — 11 tests, no network required
- GitHub Actions CI workflow (Python 3.10, 3.11, 3.12)
- `.github/` templates for issues and pull requests

### Changed
- `_extract_indicators()` in backtester now re-computes from raw OHLCV to avoid stale columns
- `get_latest_values()` now uses safe float conversion to handle NaN/None from pandas-ta
- ATR calculation explicitly casts to float dtype to fix pandas-ta type error

---

## [2.0.0] — 2026-04-27

### Added
- **V2 Monitor** (`v2_monitor.py`) — strategy engine
- Support & Resistance detection via pivot analysis + price clustering + touch scoring
- Breakout detector with 5 false-breakout rejection filters
- Multi-timeframe trend analyzer (short/medium/long-term)
- `RiskManager` — fixed-fractional position sizing, ATR-based stops, S/R-anchored targets
- `TradeSetup` dataclass with full entry/stop/target/quantity/R:R output
- AI reasoning layer (`ai/reasoning.py`) via Claude API — interprets signals, does not generate them
- Regime-aware signal adjustment (long-only, short-only, reduce-size modes)
- Formatted Telegram trade setup alerts with exact price levels
- `/analyze` command in Telegram bot returns full trade setup

---

## [1.0.0] — 2026-04-27

### Added
- **V1 Monitor** (`v1_monitor.py`) — foundation system
- `DataFetcher` — Yahoo Finance wrapper with 5-minute caching
- `IndicatorEngine` — RSI, EMA 20/50/200, MACD, Bollinger Bands, ATR, ADX, Stochastic, OBV
- `SignalGenerator` — 6-factor weighted composite scoring (RSI, MA, MACD, Volume, BB, ADX)
- Candlestick pattern detection (doji, hammer, shooting star, engulfing)
- `TelegramAlert` — signal change deduplication, confidence bar visualisation
- Schedule-based monitoring loop with NSE market hours detection
- Interactive Telegram command bot (`/analyze`, `/quote`, `/signals`, `/regime`, `/portfolio`)
- Flask REST API with 8 endpoints
- Single-file web dashboard with Chart.js (dark theme, 4 pages)
- `PortfolioTracker` — JSON-persisted positions
- Centralized config (`config/settings.py`) and rotating logger
- `setup.sh` one-command environment setup
- `SETUP_GUIDE.md` step-by-step instructions
