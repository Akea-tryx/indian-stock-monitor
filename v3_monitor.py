"""
v3_monitor.py
VERSION 3 — Advanced Professional System

New features over V2:
- Market regime detection → adaptive strategy
- Portfolio position tracking
- Backtesting (run via --backtest flag)
- Strategy optimization (run via --optimize flag)
- Position-size reduction in high-volatility regimes

Usage:
    python v3_monitor.py               # live monitoring
    python v3_monitor.py --backtest    # run backtests on watched stocks
    python v3_monitor.py --optimize    # run parameter optimization
    python v3_monitor.py --portfolio   # show portfolio summary
    python v3_monitor.py --once        # single scan
"""
import argparse
import json
import sys
import time
from datetime import datetime

import pytz
import schedule

from config.settings import config
from data.fetcher import DataFetcher
from analysis.indicators import IndicatorEngine
from analysis.signals import SignalGenerator
from strategies.support_resistance import SupportResistance
from strategies.breakout import BreakoutDetector, TrendAnalyzer
from risk.manager import RiskManager
from ai.reasoning import AIReasoner
from ai.regime import RegimeDetector
from backtesting.engine import BacktestEngine
from backtesting.optimizer import StrategyOptimizer
from portfolio.tracker import PortfolioTracker, Position
from alerts.telegram_bot import TelegramAlert
from v2_monitor import MonitorV2
from utils.logger import get_logger

logger = get_logger("v3_monitor")
IST = pytz.timezone(config.TIMEZONE)


class MonitorV3(MonitorV2):
    """
    V3: Extends V2 with regime-adaptive strategy, portfolio tracking,
    backtesting, and optimization.
    """

    def __init__(self, capital: float = None):
        super().__init__(capital=capital)
        self.regime_detector = RegimeDetector()
        self.portfolio = PortfolioTracker()
        self.backtester = BacktestEngine(initial_capital=capital or config.DEFAULT_CAPITAL)
        self.optimizer = StrategyOptimizer(initial_capital=capital or config.DEFAULT_CAPITAL)

    def run_once(self, tickers: list[str] = None) -> list[dict]:
        """V3 analysis with regime detection integrated."""
        tickers = tickers or config.WATCH_LIST
        results = []
        now_ist = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST")

        logger.info(f"── V3 Scan at {now_ist} ──")

        for ticker in tickers:
            try:
                result = self._analyze_ticker_v3(ticker, now_ist)
                if result:
                    results.append(result)
                    self._handle_setup(result, ticker)
                    self._check_portfolio_alerts(ticker, result)
            except Exception as e:
                logger.error(f"V3 error for {ticker}: {e}", exc_info=True)

        return results

    def _analyze_ticker_v3(self, ticker: str, timestamp: str) -> dict | None:
        """V3 pipeline: V2 analysis + regime detection + portfolio check."""
        # Run V2 analysis
        result = self._analyze_ticker(ticker, timestamp)
        if not result:
            return None

        # Detect market regime
        df = self.fetcher.get_daily(ticker, days=180)
        if df is not None and len(df) >= 60:
            df = IndicatorEngine.add_all(df)
            ind = result.get("indicators") or IndicatorEngine.get_latest_values(df)
            regime = self.regime_detector.detect(df, ind)
            result["regime"] = regime.to_dict()

            # Apply regime adjustments to signal
            result = self._apply_regime_adjustments(result, regime)

            logger.info(
                f"{ticker}: Regime={regime.regime} "
                f"(conf={regime.confidence:.2f}) | "
                f"Bias={regime.adjustments.get('bias', 'neutral')}"
            )

        return result

    def _apply_regime_adjustments(self, result: dict, regime) -> dict:
        """
        Modify signal direction/confidence based on market regime.

        Rules:
        - long_only regime: SELL signals → HOLD
        - short_only regime: BUY signals → HOLD
        - reduce_size regime: halve position quantity
        """
        bias = regime.adjustments.get("bias", "neutral")
        direction = result.get("direction", "HOLD")
        ts = result.get("trade_setup")

        # Override direction based on regime bias
        if bias == "long_only" and direction == "SELL":
            logger.info(f"{result['ticker']}: Regime overrides SELL → HOLD (long_only regime)")
            result["direction"] = "HOLD"
            result["regime_override"] = "SELL suppressed in strong uptrend"

        elif bias == "short_only" and direction == "BUY":
            logger.info(f"{result['ticker']}: Regime overrides BUY → HOLD (short_only regime)")
            result["direction"] = "HOLD"
            result["regime_override"] = "BUY suppressed in strong downtrend"

        elif bias == "reduce_size" and ts:
            # High volatility: reduce position size by 50%
            ts["quantity"] = max(1, ts["quantity"] // 2)
            ts["risk_amount"] = round(ts["risk_amount"] * 0.5, 2)
            ts["capital_required"] = round(ts["entry"] * ts["quantity"], 2)
            result["trade_setup"] = ts
            result["regime_override"] = "Position size halved due to high volatility"
            logger.info(f"{result['ticker']}: Position size reduced 50% (high vol regime)")

        return result

    def _check_portfolio_alerts(self, ticker: str, result: dict):
        """
        Check if any open portfolio positions have hit stop/target.
        """
        summary = self.portfolio.get_summary()
        positions = {p["ticker"]: p for p in summary["positions"]}

        if ticker not in positions:
            return

        pos = positions[ticker]
        price = result["price"]

        # Check stop loss
        if pos["direction"] == "BUY" and price <= pos["stop"]:
            closed = self.portfolio.close_position(ticker, price, "stop_loss")
            if closed:
                self.telegram.send(
                    f"🛑 <b>Stop Loss Hit — {pos['ticker']}</b>\n"
                    f"Exit: ₹{price:,.2f} | P&L: ₹{closed.pnl:+,.2f} "
                    f"({closed.pnl_pct:+.2f}%)"
                )

        # Check target 1
        elif pos["direction"] == "BUY" and price >= pos["t1"]:
            self.telegram.send(
                f"🎯 <b>Target 1 Hit — {pos['ticker']}</b>\n"
                f"Price: ₹{price:,.2f} | T1: ₹{pos['t1']:,.2f}\n"
                f"Consider partial exit or trail stop."
            )

        # Check target 2
        elif pos["direction"] == "BUY" and price >= pos["t2"]:
            closed = self.portfolio.close_position(ticker, price, "target_2")
            if closed:
                self.telegram.send(
                    f"🏆 <b>Target 2 Hit — {pos['ticker']}</b>\n"
                    f"Exit: ₹{price:,.2f} | P&L: ₹{closed.pnl:+,.2f} "
                    f"({closed.pnl_pct:+.2f}%)"
                )

    # ── Backtesting ───────────────────────────────────────────────

    def run_backtest(
        self, tickers: list[str] = None, days: int = config.BACKTEST_DAYS
    ) -> list:
        """Run backtest on all watched stocks and print results."""
        tickers = tickers or config.WATCH_LIST
        results = []

        for ticker in tickers:
            logger.info(f"Running backtest for {ticker} ({days} days)...")
            name = config.STOCK_NAMES.get(ticker, ticker)

            df = self.fetcher.get_daily(ticker, days=days, use_cache=False)
            if df is None or len(df) < 100:
                logger.warning(f"Insufficient data for {ticker} backtest")
                continue

            df = IndicatorEngine.add_all(df)

            result = self.backtester.run(
                df=df,
                ticker=ticker,
                strategy_name="V3_MultiFactor",
            )
            result.print_report()
            results.append(result)

            # Send backtest summary to Telegram
            d = result.to_dict()
            msg = (
                f"📊 <b>Backtest: {name}</b>\n"
                f"Period: {d['period']}\n"
                f"Return: {d['total_return']} | Trades: {d['total_trades']}\n"
                f"Win Rate: {d['win_rate']} | Sharpe: {d['sharpe_ratio']}\n"
                f"Max DD: {d['max_drawdown']} | PF: {d['profit_factor']}"
            )
            self.telegram.send(msg)

        return results

    # ── Optimization ─────────────────────────────────────────────

    def run_optimization(
        self, tickers: list[str] = None, days: int = config.BACKTEST_DAYS
    ):
        """Run parameter optimization and print top results."""
        tickers = tickers or config.WATCH_LIST

        for ticker in tickers:
            logger.info(f"Optimizing strategy for {ticker}...")
            name = config.STOCK_NAMES.get(ticker, ticker)

            df = self.fetcher.get_daily(ticker, days=days, use_cache=False)
            if df is None or len(df) < 150:
                continue

            # Run grid search
            top_results = self.optimizer.optimize(df, ticker, top_n=5)

            print(f"\n{'═'*60}")
            print(f"  TOP PARAMETERS — {name}")
            print(f"{'═'*60}")
            print(f"  {'Rank':<5} {'Sharpe':>7} {'Return%':>8} {'WinRate':>8} "
                  f"{'MaxDD%':>8} {'Trades':>7}")
            print(f"  {'─'*52}")
            for i, r in enumerate(top_results, 1):
                d = r.to_dict()
                print(
                    f"  {i:<5} {d['sharpe']:>7.3f} {d['return_pct']:>7.2f}% "
                    f"{d['win_rate']:>7.1f}% {d['max_dd_pct']:>7.2f}% "
                    f"{d['trades']:>7}"
                )
                print(f"        Params: {r.params}")

            # Walk-forward validation on best params
            if top_results:
                wf = self.optimizer.walk_forward_validate(
                    df, ticker, top_results[0].params
                )
                print(f"\n  Walk-Forward Validation:")
                print(f"    In-sample:  Return={wf['in_sample']['total_return']} "
                      f"Sharpe={wf['in_sample']['sharpe_ratio']}")
                print(f"    Out-sample: Return={wf['out_of_sample']['total_return']} "
                      f"Sharpe={wf['out_of_sample']['sharpe_ratio']}")
                deg = wf.get("degradation", {})
                robust = "✅ Robust" if deg.get("is_robust") else "⚠️  May be overfit"
                print(f"    Assessment: {robust}")

    # ── Portfolio ─────────────────────────────────────────────────

    def show_portfolio(self):
        """Print portfolio and update with current prices."""
        quotes = self.fetcher.get_multiple_quotes(config.WATCH_LIST)
        prices = {
            t: q.get("price", 0)
            for t, q in quotes.items()
            if "error" not in q
        }
        self.portfolio.update_prices(prices)
        self.portfolio.print_portfolio()


# ── CLI Entry ──────────────────────────────────────────────────────
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Indian Stock Monitor V3")
    parser.add_argument("--once", action="store_true", help="Single scan")
    parser.add_argument("--backtest", action="store_true", help="Run backtests")
    parser.add_argument("--optimize", action="store_true", help="Optimize parameters")
    parser.add_argument("--portfolio", action="store_true", help="Show portfolio")
    parser.add_argument("--ticker", type=str, help="Single ticker")
    parser.add_argument("--capital", type=float, default=config.DEFAULT_CAPITAL)
    parser.add_argument("--all-hours", action="store_true")
    args = parser.parse_args()

    tickers = [args.ticker] if args.ticker else config.WATCH_LIST
    monitor = MonitorV3(capital=args.capital)

    if args.backtest:
        monitor.run_backtest(tickers)
        sys.exit(0)

    if args.optimize:
        monitor.run_optimization(tickers)
        sys.exit(0)

    if args.portfolio:
        monitor.show_portfolio()
        sys.exit(0)

    if args.once:
        results = monitor.run_once(tickers)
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
        logger.info("V3 Monitor stopped.")
