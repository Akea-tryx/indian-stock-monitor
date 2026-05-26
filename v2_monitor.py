"""
v2_monitor.py
VERSION 2 — Strategy Engine

Upgrades V1 with:
- Support & resistance level detection
- Breakout detection with false-breakout filters
- Multi-timeframe trend analysis
- Risk management (position sizing + trade levels)
- AI reasoning layer (Claude) for signal interpretation

Usage:
    python v2_monitor.py             # continuous monitoring
    python v2_monitor.py --once      # single scan
    python v2_monitor.py --report    # detailed report mode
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
from strategies.support_resistance import SupportResistance
from strategies.breakout import BreakoutDetector, TrendAnalyzer
from risk.manager import RiskManager, TradeSetup
from ai.reasoning import AIReasoner
from alerts.telegram_bot import TelegramAlert
from utils.logger import get_logger

logger = get_logger("v2_monitor")
IST = pytz.timezone(config.TIMEZONE)


class MonitorV2:
    """
    V2: Strategy-based analysis with full trade setup generation.
    
    Signal flow:
    1. Fetch OHLCV → Calculate indicators (V1)
    2. Detect S/R levels → Analyze breakouts
    3. Assess multi-timeframe trend
    4. Calculate trade setup (entry/stop/target/qty)
    5. AI interprets and validates the setup
    6. Send complete trade setup via Telegram
    """

    def __init__(self, capital: float = None):
        self.fetcher = DataFetcher()
        self.indicator_engine = IndicatorEngine()
        self.signal_gen = SignalGenerator()
        self.sr_detector = SupportResistance()
        self.breakout_detector = BreakoutDetector()
        self.trend_analyzer = TrendAnalyzer()
        self.risk_manager = RiskManager(capital=capital or config.DEFAULT_CAPITAL)
        self.ai = AIReasoner()
        self.telegram = TelegramAlert()

        self._last_signals: dict[str, str] = {}
        self._run_count = 0

    def run_once(self, tickers: list[str] = None) -> list[dict]:
        """
        Full V2 analysis cycle.
        Returns list of complete trade setup dicts.
        """
        tickers = tickers or config.WATCH_LIST
        setups = []
        now_ist = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST")

        logger.info(f"── V2 Scan #{self._run_count + 1} at {now_ist} ──")

        for ticker in tickers:
            try:
                setup = self._analyze_ticker(ticker, now_ist)
                if setup:
                    setups.append(setup)
                    self._handle_setup(setup, ticker)
            except Exception as e:
                logger.error(f"V2 error for {ticker}: {e}", exc_info=True)

        self._run_count += 1
        return setups

    def _analyze_ticker(self, ticker: str, timestamp: str) -> dict | None:
        """Complete V2 analysis pipeline."""
        logger.info(f"V2 analyzing {ticker}...")

        # 1. Data + Indicators
        df = self.fetcher.get_daily(ticker, days=180)
        if df is None or len(df) < 60:
            logger.warning(f"Insufficient data for {ticker}")
            return None

        df = IndicatorEngine.add_all(df)
        ind = IndicatorEngine.get_latest_values(df)
        if not ind:
            return None

        # 2. Basic Signal (V1)
        signal = self.signal_gen.generate(ticker, ind, timestamp)

        # 3. Support & Resistance
        sr_data = self.sr_detector.detect(df)
        price_position = self.sr_detector.classify_position(ind["close"], sr_data)

        # 4. Breakout Analysis
        breakout = self.breakout_detector.detect(df, sr_data, ind)

        # 5. Trend Analysis
        trend = self.trend_analyzer.analyze(df, ind)

        # 6. Determine final direction
        direction = self._determine_direction(signal, breakout, trend, price_position)

        # 7. Trade Setup (only for BUY/SELL)
        trade_setup = None
        if direction in ("BUY", "SELL") and signal.confidence >= 0.35:
            trade_setup = self._calculate_trade_setup(
                ticker, direction, ind, sr_data, signal
            )
            # Validate R/R
            if trade_setup and not self.risk_manager.validate_rr(trade_setup):
                logger.info(
                    f"{ticker}: Setup rejected — R/R {trade_setup.rr_ratio_2:.1f} < "
                    f"{config.DEFAULT_RR_RATIO}"
                )
                direction = "HOLD"

        # 8. AI Reasoning
        ai_result = self.ai.analyze(
            ticker=ticker,
            signal_type=direction,
            confidence=signal.confidence,
            indicators=ind,
            sr_data=sr_data,
            trend_data=trend,
            trade_setup=trade_setup.to_dict() if trade_setup else None,
        )

        # Adjust confidence with AI modifier
        final_confidence = min(
            1.0,
            max(0.0, signal.confidence + ai_result.get("confidence_adjustment", 0))
        )

        # 9. Compile full result
        name = config.STOCK_NAMES.get(ticker, ticker)
        result = {
            "ticker": ticker,
            "name": name,
            "direction": direction,
            "confidence": round(final_confidence, 3),
            "price": ind["close"],
            "timestamp": timestamp,
            # Strategy details
            "price_position": price_position,
            "breakout": breakout,
            "trend": trend,
            "sr_data": sr_data,
            # Signal reasons
            "signal_reasons": signal.reasons,
            # Trade setup
            "trade_setup": trade_setup.to_dict() if trade_setup else None,
            # AI output
            "ai_reasoning": ai_result.get("reasoning", ""),
            "ai_risks": ai_result.get("key_risks", []),
            "ai_recommendation": ai_result.get("recommendation", ""),
            "market_context": ai_result.get("market_context", ""),
        }

        self._log_v2_summary(result)
        return result

    def _determine_direction(
        self,
        signal: Signal,
        breakout: dict,
        trend: dict,
        price_position: str,
    ) -> str:
        """
        Combine V1 signal with V2 strategy factors to get final direction.
        
        Upgrade logic:
        - Confirmed breakout + V1 BUY → strong BUY
        - BUY signal but at_resistance → downgrade to HOLD
        - SELL signal but at_support → downgrade to HOLD
        - Trend alignment boosts/dampens signal
        """
        base = signal.signal

        # Confirmed breakout overrides V1 signal
        if breakout.get("confirmed"):
            if breakout["breakout_type"] == "bullish":
                logger.info("Confirmed bullish breakout — upgrading to BUY")
                return "BUY"
            elif breakout["breakout_type"] == "bearish":
                logger.info("Confirmed bearish breakdown — upgrading to SELL")
                return "SELL"

        # Reject conflicting setups
        if base == "BUY" and price_position == "at_resistance":
            logger.info("BUY signal but price at resistance — holding")
            return "HOLD"
        if base == "SELL" and price_position == "at_support":
            logger.info("SELL signal but price at support — holding")
            return "HOLD"

        # Dampen signals against long-term trend
        if base == "BUY" and trend.get("long_term") == "downtrend":
            if trend.get("alignment_score", 0) < -0.5:
                logger.info("BUY in strong long-term downtrend — downgrading to HOLD")
                return "HOLD"

        return base

    def _calculate_trade_setup(
        self,
        ticker: str,
        direction: str,
        ind: dict,
        sr_data: dict,
        signal: Signal,
    ) -> TradeSetup | None:
        """Calculate position sizing and levels."""
        try:
            if direction == "BUY":
                return self.risk_manager.calculate_long_setup(
                    ticker=ticker,
                    entry=ind["close"],
                    atr=ind["atr"],
                    strategy="V2 Multi-Factor",
                    confidence=signal.confidence,
                    nearest_support=sr_data.get("nearest_support"),
                    nearest_resistance=sr_data.get("nearest_resistance"),
                )
            elif direction == "SELL":
                return self.risk_manager.calculate_short_setup(
                    ticker=ticker,
                    entry=ind["close"],
                    atr=ind["atr"],
                    strategy="V2 Multi-Factor",
                    confidence=signal.confidence,
                    nearest_support=sr_data.get("nearest_support"),
                    nearest_resistance=sr_data.get("nearest_resistance"),
                )
        except Exception as e:
            logger.error(f"Trade setup calculation failed: {e}")
            return None

    def _handle_setup(self, setup: dict, ticker: str):
        """Send Telegram alert if signal changed or is high-confidence."""
        direction = setup["direction"]
        prev = self._last_signals.get(ticker)
        changed = prev != direction
        high_conf = setup["confidence"] >= 0.70

        if changed or (high_conf and direction != "HOLD"):
            self._send_v2_alert(setup)

        self._last_signals[ticker] = direction

    def _send_v2_alert(self, result: dict):
        """Format and send V2 alert via Telegram."""
        direction = result["direction"]
        emoji = {"BUY": "🟢", "SELL": "🔴", "HOLD": "🟡"}.get(direction, "⚪")
        name = result["name"]
        ts = result.get("trade_setup")

        sr = result["sr_data"]
        trend = result["trend"]
        conf_bar = "▓" * round(result["confidence"] * 10) + "░" * (10 - round(result["confidence"] * 10))

        levels_section = ""
        if ts:
            levels_section = (
                f"\n<b>📍 Trade Levels</b>\n"
                f"  Entry:    ₹{ts['entry']:,.2f}\n"
                f"  Stop:     ₹{ts['stop_loss']:,.2f} (-{ts['stop_loss_pct']:.1f}%)\n"
                f"  Target 1: ₹{ts['target_1']:,.2f} (+{ts['target_1_pct']:.1f}%)\n"
                f"  Target 2: ₹{ts['target_2']:,.2f}\n"
                f"  R/R:      1:{ts['rr_ratio']:.1f}\n"
                f"  Qty:      {ts['quantity']} shares\n"
                f"  Risk:     ₹{ts['risk_amount']:,.0f}\n"
            )

        breakout_section = ""
        if result["breakout"].get("breakout_type"):
            bt = result["breakout"]
            status = "✅ CONFIRMED" if bt["confirmed"] else "⚠️ UNCONFIRMED"
            breakout_section = (
                f"\n<b>💥 Breakout: {bt['breakout_type'].upper()} {status}</b>\n"
                f"  Level: ₹{bt.get('level_broken', 0):,.2f}\n"
                f"  Quality: {bt.get('quality_score', 0)*100:.0f}%\n"
            )

        msg = (
            f"{emoji} <b>{direction} — {name}</b>\n"
            f"{'═' * 35}\n"
            f"💰 Price: ₹{result['price']:,.2f}\n"
            f"📊 Confidence: {conf_bar} {result['confidence']*100:.0f}%\n"
            f"\n"
            f"<b>📈 Trend:</b> {trend.get('short_term','?')} / "
            f"{trend.get('medium_term','?')} / {trend.get('long_term','?')}\n"
            f"<b>🗺️ Regime:</b> {trend.get('regime','?')}\n"
            f"\n"
            f"<b>🎯 S/R Levels</b>\n"
            f"  Support:    ₹{sr.get('nearest_support', 0):,.2f} "
            f"({sr.get('support_distance_pct', 0):.1f}% below)\n"
            f"  Resistance: ₹{sr.get('nearest_resistance', 0):,.2f} "
            f"({sr.get('resistance_distance_pct', 0):.1f}% above)\n"
            f"{levels_section}"
            f"{breakout_section}"
            f"\n<b>🤖 AI Analysis</b>\n"
            f"  {result.get('ai_reasoning', 'N/A')}\n"
            f"\n<b>⚠️ Risks:</b> {', '.join(result.get('ai_risks', []))}\n"
            f"\n🕐 {result['timestamp']}\n"
            f"<i>Not financial advice.</i>"
        )

        self.telegram.send(msg)

    def _log_v2_summary(self, result: dict):
        """Console log for V2 result."""
        ts = result.get("trade_setup")
        logger.info(
            f"{result['name']}: ₹{result['price']} | {result['direction']} "
            f"(conf={result['confidence']:.2f}) | "
            f"Regime={result['trend'].get('regime')} | "
            f"Position={result['price_position']}"
            + (f" | Entry=₹{ts['entry']} Stop=₹{ts['stop_loss']} T2=₹{ts['target_2']}" if ts else "")
        )

    def print_detailed_report(self, results: list[dict]):
        """Print a detailed console report for all analyzed stocks."""
        print("\n" + "═" * 70)
        print("  V2 STRATEGY REPORT")
        print(f"  {datetime.now(IST).strftime('%Y-%m-%d %H:%M IST')}")
        print("═" * 70)

        for r in results:
            ts = r.get("trade_setup")
            print(f"\n{'─' * 70}")
            print(f"  {r['name']} ({r['ticker']})")
            print(f"  Signal: {r['direction']} | Confidence: {r['confidence']*100:.0f}%")
            print(f"  Price: ₹{r['price']:,.2f} | Position: {r['price_position']}")
            print(f"  Trend: {r['trend'].get('short_term')} / {r['trend'].get('medium_term')} / {r['trend'].get('long_term')}")
            print(f"  Regime: {r['trend'].get('regime')}")
            sr = r['sr_data']
            print(f"  Support: ₹{sr.get('nearest_support',0):,.2f} | Resistance: ₹{sr.get('nearest_resistance',0):,.2f}")

            if ts:
                print(f"\n  TRADE SETUP:")
                print(f"    Entry:    ₹{ts['entry']:,.2f}")
                print(f"    Stop:     ₹{ts['stop_loss']:,.2f} (-{ts['stop_loss_pct']:.1f}%)")
                print(f"    T1:       ₹{ts['target_1']:,.2f} (+{ts['target_1_pct']:.1f}%)")
                print(f"    T2:       ₹{ts['target_2']:,.2f}")
                print(f"    R/R:      1:{ts['rr_ratio']:.1f}")
                print(f"    Qty:      {ts['quantity']} shares")
                print(f"    Risk:     ₹{ts['risk_amount']:,.0f}")

            if r.get('ai_reasoning'):
                print(f"\n  AI: {r['ai_reasoning']}")
                print(f"  Risks: {', '.join(r.get('ai_risks', []))}")

        print("\n" + "═" * 70)


# ── CLI Entry ──────────────────────────────────────────────────────
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Indian Stock Monitor V2")
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--report", action="store_true", help="Detailed report")
    parser.add_argument("--ticker", type=str)
    parser.add_argument("--capital", type=float, default=config.DEFAULT_CAPITAL)
    parser.add_argument("--all-hours", action="store_true")
    args = parser.parse_args()

    tickers = [args.ticker] if args.ticker else config.WATCH_LIST
    monitor = MonitorV2(capital=args.capital)

    if args.once or args.report:
        results = monitor.run_once(tickers)
        if args.report:
            monitor.print_detailed_report(results)
        sys.exit(0)

    # Continuous monitoring
    from v1_monitor import is_market_hours

    def job():
        if not args.all_hours and not is_market_hours():
            return
        monitor.run_once(tickers)

    monitor.telegram.send_startup_message(tickers)
    job()
    schedule.every(config.MONITOR_INTERVAL_MINUTES).minutes.do(job)

    try:
        while True:
            schedule.run_pending()
            time.sleep(30)
    except KeyboardInterrupt:
        logger.info("V2 Monitor stopped.")
