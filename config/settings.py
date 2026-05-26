"""
config/settings.py
Central configuration for Indian Stock Monitor
"""
import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    # ── Telegram ──────────────────────────────────────────
    TELEGRAM_BOT_TOKEN: str = os.getenv("TELEGRAM_BOT_TOKEN", "")
    TELEGRAM_CHAT_ID: str = os.getenv("TELEGRAM_CHAT_ID", "")

    # ── AI ────────────────────────────────────────────────
    ANTHROPIC_API_KEY: str = os.getenv("ANTHROPIC_API_KEY", "")
    ALPHA_VANTAGE_KEY: str = os.getenv("ALPHA_VANTAGE_KEY", "")

    # ── Watchlist ─────────────────────────────────────────
    WATCH_LIST: list[str] = os.getenv(
        "WATCH_LIST", "NMDC.NS,TATASTEEL.NS"
    ).split(",")

    STOCK_NAMES: dict[str, str] = {
        "NMDC.NS": "NMDC Ltd",
        "TATASTEEL.NS": "Tata Steel Ltd",
    }

    # ── Schedule ──────────────────────────────────────────
    MONITOR_INTERVAL_MINUTES: int = int(
        os.getenv("MONITOR_INTERVAL_MINUTES", 15)
    )
    TIMEZONE: str = os.getenv("TIMEZONE", "Asia/Kolkata")

    # Market hours IST
    MARKET_OPEN_HOUR: int = 9
    MARKET_OPEN_MIN: int = 15
    MARKET_CLOSE_HOUR: int = 15
    MARKET_CLOSE_MIN: int = 30

    # ── Data ──────────────────────────────────────────────
    HISTORY_DAYS: int = 365          # 1 year for analysis
    BACKTEST_DAYS: int = 365 * 3     # 3 years for backtesting
    INTRADAY_INTERVAL: str = "15m"   # 15-minute candles intraday
    DAILY_INTERVAL: str = "1d"

    # ── Technical Indicators ──────────────────────────────
    RSI_PERIOD: int = 14
    RSI_OVERSOLD: float = 30.0
    RSI_OVERBOUGHT: float = 70.0

    EMA_SHORT: int = 20
    EMA_MEDIUM: int = 50
    EMA_LONG: int = 200

    MACD_FAST: int = 12
    MACD_SLOW: int = 26
    MACD_SIGNAL: int = 9

    BB_PERIOD: int = 20
    BB_STD: float = 2.0

    VOLUME_MA_PERIOD: int = 20
    VOLUME_SPIKE_MULTIPLIER: float = 1.5

    ATR_PERIOD: int = 14

    # ── Strategy ──────────────────────────────────────────
    SR_LOOKBACK: int = 50            # candles for S/R detection
    SR_ZONE_PCT: float = 0.5         # ±0.5% zone around S/R level
    BREAKOUT_CONFIRM_CANDLES: int = 2

    # ── Risk Management ───────────────────────────────────
    DEFAULT_CAPITAL: float = float(os.getenv("DEFAULT_CAPITAL", 100000))
    MAX_RISK_PCT: float = float(os.getenv("MAX_RISK_PER_TRADE_PCT", 2.0))
    DEFAULT_RR_RATIO: float = 2.0    # minimum 1:2 risk/reward
    ATR_STOP_MULTIPLIER: float = 1.5 # stop = 1.5x ATR from entry

    # ── Logging ───────────────────────────────────────────
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
    LOG_DIR: str = "logs"
    LOG_FILE: str = "logs/monitor.log"

    # ── Flask Dashboard ───────────────────────────────────
    FLASK_HOST: str = "0.0.0.0"
    FLASK_PORT: int = 5000
    FLASK_DEBUG: bool = False


config = Config()
