"""
v1_monitor.py
VERSION 1 — Foundation Monitor

Runs a continuous monitoring loop for NMDC.NS and TATASTEEL.NS:
1. Fetches daily + intraday OHLCV data
2. Calculates all technical indicators
3. Generates Buy/Sell/Hold signals
4. Sends Telegram alerts on signal changes

Usage:
    python v1_monitor.py              # run continuously
    python v1_monitor.py --once       # single run (for testing)
    python v1_monitor.py --ticker NMDC.NS  # single ticker
"""
import argparse
import sys
import time
from datetime import datetime

import pytz
import schedule

from config.settings import config
from data.fetcher import DataFetcher
from analysis.indicators import IndicatorEngine
from analysis.signals import SignalGenerator, Signal
from alerts.telegram_bot import TelegramAlert
from utils.logger import get_logger

logger = get_logger("v1_monitor")

IST = pytz.timezone(config.TIMEZONE)


class MonitorV1:
    """
    Version 1: Basic monitoring with technical signals and Telegram alerts.
    
    Signal change tracking prevents spam:
    - Only sends alert when signal changes (BUY→HOLD, HOLD→SELL, etc.)
    - Logs all signals regardless
    """

    def __init__(self):
        self.fetcher = DataFetcher()
        self.indicator_engine = IndicatorEngine()
        self.signal_gen = SignalGenerator()
        self.telegram = TelegramAlert()

        # Track last signal per ticker to detect changes
        self._last_signals: dict[str, Signal] = {}
        self._run_count = 0

    def run_once(self, tickers: list[str] = None) -> list[Signal]:
        """
        Run one full cycle: fetch → indicators → signal → alert.
        Returns list of Signal objects generated.
        """
        tickers = tickers or config.WATCH_LIST
        signals = []
        now_ist = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST")

        logger.info(f"── Scan #{self._run_count + 1} at {now_ist} ──")

        for ticker in tickers:
            try:
                signal = self._analyze_ticker(ticker, now_ist)
                if signal:
                    signals.append(signal)
                    self._handle_signal(signal)
            except Exception as e:
                logger.error(f"Error analyzing {ticker}: {e}", exc_info=True)
                self.telegram.send_error(f"Analysis failed for {ticker}: {e}")

        self._run_count += 1
        return signals

    def _analyze_ticker(self, ticker: str, timestamp: str) -> Signal | None:
        """Full analysis pipeline for a single ticker."""
        logger.info(f"Analyzing {ticker}...")

        # 1. Fetch data (90 days for indicators to warm up)
        df = self.fetcher.get_daily(ticker, days=120)
        if df is None or len(df) < 50:
            logger.warning(f"Insufficient data for {ticker} (got {len(df) if df is not None else 0} rows)")
            return None

        # 2. Calculate indicators
        df = IndicatorEngine.add_all(df)

        # 3. Extract latest values
        ind = IndicatorEngine.get_latest_values(df)
        if not ind:
            logger.warning(f"Could not extract indicators for {ticker}")
            return None

        # 4. Generate signal
        signal = self.signal_gen.generate(ticker, ind, timestamp)

        # 5. Add candlestick pattern context
        patterns = IndicatorEngine.detect_candlestick_patterns(df)
        active_patterns = [k for k, v in patterns.items() if v]
        if active_patterns:
            signal.reasons.append(f"Pattern: {', '.join(active_patterns)}")

        # Log summary
        name = config.STOCK_NAMES.get(ticker, ticker)
        logger.info(
            f"{name}: ₹{signal.price} | {signal.signal} "
            f"(conf={signal.confidence:.2f}) | RSI={ind['rsi']:.1f} "
            f"| Vol={ind['volume_ratio']:.1f}x"
        )

        return signal

    def _handle_signal(self, signal: Signal):
        """
        Compare with last signal. Send Telegram alert only on change
        OR if confidence is very high (≥0.8) regardless.
        """
        ticker = signal.ticker
        prev = self._last_signals.get(ticker)
        name = config.STOCK_NAMES.get(ticker, ticker)

        signal_changed = prev is None or prev.signal != signal.signal
        high_confidence = signal.confidence >= 0.80

        if signal_changed:
            if prev:
                logger.info(
                    f"Signal change: {ticker} {prev.signal} → {signal.signal}"
                )
            self.telegram.send_signal_alert(signal, name)

        elif high_confidence and signal.signal != "HOLD":
            # Re-alert on strong signals even without change
            logger.info(f"High-confidence alert for {ticker}: {signal.signal}")
            self.telegram.send_signal_alert(signal, name)

        self._last_signals[ticker] = signal

    def print_summary(self, signals: list[Signal]):
        """Print a formatted console summary."""
        print("\n" + "═" * 60)
        print(f"  SCAN SUMMARY — {datetime.now(IST).strftime('%Y-%m-%d %H:%M IST')}")
        print("═" * 60)
        for sig in signals:
            name = config.STOCK_NAMES.get(sig.ticker, sig.ticker)
            bar = "▓" * round(sig.confidence * 10) + "░" * (10 - round(sig.confidence * 10))
            print(
                f"  {sig.emoji()} {name:<20} ₹{sig.price:>8,.2f} "
                f"│ {sig.signal:<4} │ {bar} {sig.confidence*100:.0f}%"
            )
        print("═" * 60 + "\n")


def is_market_hours() -> bool:
    """Returns True during NSE market hours (9:15 AM – 3:30 PM IST, Mon–Fri)."""
    now = datetime.now(IST)
    if now.weekday() >= 5:  # Saturday=5, Sunday=6
        return False
    market_open = now.replace(
        hour=config.MARKET_OPEN_HOUR,
        minute=config.MARKET_OPEN_MIN,
        second=0,
        microsecond=0,
    )
    market_close = now.replace(
        hour=config.MARKET_CLOSE_HOUR,
        minute=config.MARKET_CLOSE_MIN,
        second=0,
        microsecond=0,
    )
    return market_open <= now <= market_close


def run_monitor(tickers: list[str] = None, market_hours_only: bool = True):
    """
    Main monitoring loop with schedule.
    
    Args:
        tickers: List of NSE tickers (default: from config)
        market_hours_only: Only run scans during NSE market hours
    """
    monitor = MonitorV1()
    tickers = tickers or config.WATCH_LIST

    logger.info("=" * 60)
    logger.info("  Indian Stock Monitor V1 — STARTING")
    logger.info(f"  Watching: {', '.join(tickers)}")
    logger.info(f"  Interval: {config.MONITOR_INTERVAL_MINUTES} minutes")
    logger.info("=" * 60)

    monitor.telegram.send_startup_message(tickers)

    def job():
        if market_hours_only and not is_market_hours():
            logger.debug("Outside market hours — skipping scan")
            return
        signals = monitor.run_once(tickers)
        monitor.print_summary(signals)

    # Run immediately on start
    job()

    # Then schedule
    schedule.every(config.MONITOR_INTERVAL_MINUTES).minutes.do(job)

    logger.info("Scheduler running. Press Ctrl+C to stop.")
    try:
        while True:
            schedule.run_pending()
            time.sleep(30)
    except KeyboardInterrupt:
        logger.info("Monitor stopped by user.")


# ── CLI Entry Point ────────────────────────────────────────────────
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Indian Stock Monitor V1")
    parser.add_argument(
        "--once", action="store_true", help="Run one scan and exit"
    )
    parser.add_argument(
        "--ticker", type=str, help="Analyze a single ticker (e.g., NMDC.NS)"
    )
    parser.add_argument(
        "--all-hours",
        action="store_true",
        help="Run even outside market hours",
    )
    args = parser.parse_args()

    tickers = [args.ticker] if args.ticker else config.WATCH_LIST

    if args.once:
        monitor = MonitorV1()
        signals = monitor.run_once(tickers)
        monitor.print_summary(signals)
        sys.exit(0)
    else:
        run_monitor(tickers, market_hours_only=not args.all_hours)
