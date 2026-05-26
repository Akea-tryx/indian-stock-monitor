"""
backtesting/engine.py
Backtesting engine for strategy evaluation on historical data.

Simulates the V1/V2 signal logic on historical OHLCV data and
computes performance metrics: win rate, Sharpe ratio, max drawdown, etc.

Design choices:
- Bar-by-bar simulation (realistic, no lookahead bias)
- Slippage model: 0.05% per side (realistic for NSE mid-caps)
- Brokerage: ₹20/order flat (Zerodha model)
- STT + exchange charges: ~0.1% on sell side
"""
from dataclasses import dataclass, field
from typing import Literal
import numpy as np
import pandas as pd

from config.settings import config
from utils.logger import get_logger

logger = get_logger("backtesting.engine")

TradeStatus = Literal["open", "closed_profit", "closed_loss", "closed_sl", "closed_target"]


@dataclass
class Trade:
    """Single trade record."""
    ticker: str
    direction: str           # BUY or SELL
    entry_date: pd.Timestamp
    entry_price: float
    stop_loss: float
    target_1: float
    target_2: float
    quantity: int
    strategy: str

    exit_date: pd.Timestamp = None
    exit_price: float = None
    pnl: float = None
    pnl_pct: float = None
    status: TradeStatus = "open"
    bars_held: int = 0
    max_favorable: float = 0.0   # max unrealized profit
    max_adverse: float = 0.0     # max unrealized loss (MAE)

    def close(self, exit_date, exit_price, status):
        self.exit_date = exit_date
        self.exit_price = exit_price
        self.status = status

        if self.direction == "BUY":
            gross_pnl = (exit_price - self.entry_price) * self.quantity
        else:
            gross_pnl = (self.entry_price - exit_price) * self.quantity

        # Costs: slippage 0.05% each side + ₹40 brokerage + 0.1% STT
        slippage = self.entry_price * 0.0005 * self.quantity * 2
        brokerage = 40.0
        stt = exit_price * 0.001 * self.quantity
        self.pnl = round(gross_pnl - slippage - brokerage - stt, 2)
        self.pnl_pct = round(self.pnl / (self.entry_price * self.quantity) * 100, 4)

    def to_dict(self) -> dict:
        return {
            "ticker": self.ticker,
            "direction": self.direction,
            "entry_date": str(self.entry_date),
            "entry_price": self.entry_price,
            "exit_date": str(self.exit_date) if self.exit_date else None,
            "exit_price": self.exit_price,
            "stop_loss": self.stop_loss,
            "target_1": self.target_1,
            "target_2": self.target_2,
            "quantity": self.quantity,
            "pnl": self.pnl,
            "pnl_pct": self.pnl_pct,
            "status": self.status,
            "bars_held": self.bars_held,
            "strategy": self.strategy,
        }


@dataclass
class BacktestResult:
    """Aggregated backtest performance metrics."""
    ticker: str
    strategy: str
    start_date: str
    end_date: str
    initial_capital: float
    final_capital: float

    total_trades: int = 0
    winning_trades: int = 0
    losing_trades: int = 0
    win_rate: float = 0.0
    total_pnl: float = 0.0
    total_return_pct: float = 0.0
    avg_win: float = 0.0
    avg_loss: float = 0.0
    profit_factor: float = 0.0
    sharpe_ratio: float = 0.0
    sortino_ratio: float = 0.0
    max_drawdown: float = 0.0
    max_drawdown_pct: float = 0.0
    avg_bars_held: float = 0.0
    best_trade: float = 0.0
    worst_trade: float = 0.0
    trades: list = field(default_factory=list)
    equity_curve: list = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "ticker": self.ticker,
            "strategy": self.strategy,
            "period": f"{self.start_date} → {self.end_date}",
            "initial_capital": self.initial_capital,
            "final_capital": round(self.final_capital, 2),
            "total_trades": self.total_trades,
            "win_rate": f"{self.win_rate:.1f}%",
            "total_return": f"{self.total_return_pct:.2f}%",
            "profit_factor": round(self.profit_factor, 2),
            "sharpe_ratio": round(self.sharpe_ratio, 3),
            "sortino_ratio": round(self.sortino_ratio, 3),
            "max_drawdown": f"{self.max_drawdown_pct:.2f}%",
            "avg_win": round(self.avg_win, 2),
            "avg_loss": round(self.avg_loss, 2),
            "best_trade": round(self.best_trade, 2),
            "worst_trade": round(self.worst_trade, 2),
            "avg_bars_held": round(self.avg_bars_held, 1),
        }

    def print_report(self):
        """Pretty-print backtest results to console."""
        d = self.to_dict()
        print("\n" + "═" * 60)
        print(f"  BACKTEST RESULTS: {d['ticker']} | {d['strategy']}")
        print(f"  Period: {d['period']}")
        print("═" * 60)
        print(f"  Capital:        ₹{d['initial_capital']:>12,.0f}  →  ₹{d['final_capital']:>12,.2f}")
        print(f"  Total Return:   {d['total_return']:>10}")
        print(f"  Total Trades:   {d['total_trades']:>10}")
        print(f"  Win Rate:       {d['win_rate']:>10}")
        print(f"  Profit Factor:  {d['profit_factor']:>10}")
        print("─" * 60)
        print(f"  Sharpe Ratio:   {d['sharpe_ratio']:>10}")
        print(f"  Sortino Ratio:  {d['sortino_ratio']:>10}")
        print(f"  Max Drawdown:   {d['max_drawdown']:>10}")
        print("─" * 60)
        print(f"  Avg Win:        ₹{d['avg_win']:>10,.2f}")
        print(f"  Avg Loss:       ₹{d['avg_loss']:>10,.2f}")
        print(f"  Best Trade:     ₹{d['best_trade']:>10,.2f}")
        print(f"  Worst Trade:    ₹{d['worst_trade']:>10,.2f}")
        print(f"  Avg Hold:       {d['avg_bars_held']:>9.1f} bars")
        print("═" * 60 + "\n")


class BacktestEngine:
    """
    Bar-by-bar backtesting engine.

    Simulates signal generation on each historical bar and tracks
    trade entries, exits via stop-loss / target / signal reversal.

    No lookahead bias: indicators computed only on data up to bar i.
    For speed, we pre-compute indicators on the full dataset and
    use a walk-forward slice approach.
    """

    # Maximum bars to hold a trade before force-exit
    MAX_HOLD_BARS = 30

    def __init__(
        self,
        initial_capital: float = config.DEFAULT_CAPITAL,
        max_risk_pct: float = config.MAX_RISK_PCT,
        atr_multiplier: float = config.ATR_STOP_MULTIPLIER,
        rr_ratio: float = config.DEFAULT_RR_RATIO,
    ):
        self.initial_capital = initial_capital
        self.max_risk_pct = max_risk_pct / 100.0
        self.atr_multiplier = atr_multiplier
        self.rr_ratio = rr_ratio

    def run(
        self,
        df: pd.DataFrame,
        ticker: str,
        strategy_name: str = "V1_MultiFactor",
        warmup_bars: int = 60,
    ) -> BacktestResult:
        """
        Run backtest on pre-loaded OHLCV DataFrame with indicators already added.

        Args:
            df: DataFrame with full indicator suite (from IndicatorEngine.add_all)
            ticker: Ticker symbol
            strategy_name: Label for this backtest run
            warmup_bars: Skip first N bars (indicator warmup period)

        Returns:
            BacktestResult with all metrics
        """
        from analysis.signals import SignalGenerator
        signal_gen = SignalGenerator()

        df = df.copy().reset_index()
        n = len(df)

        if n < warmup_bars + 10:
            raise ValueError(f"Insufficient data: {n} bars (need {warmup_bars + 10})")

        capital = self.initial_capital
        equity_curve = [capital]
        trades: list[Trade] = []
        open_trade: Trade | None = None

        logger.info(
            f"Backtesting {ticker} | {strategy_name} | "
            f"{n - warmup_bars} bars | Capital: ₹{capital:,.0f}"
        )

        for i in range(warmup_bars, n):
            bar = df.iloc[i]
            bar_date = bar.get("Date", bar.name)
            close = float(bar["Close"])
            high = float(bar["High"])
            low = float(bar["Low"])

            # ── Manage open trade ──────────────────────────
            if open_trade:
                open_trade.bars_held += 1

                if open_trade.direction == "BUY":
                    # Update max adverse / favorable excursion
                    unrealized = (close - open_trade.entry_price) * open_trade.quantity
                    open_trade.max_favorable = max(open_trade.max_favorable, unrealized)
                    open_trade.max_adverse = min(open_trade.max_adverse, unrealized)

                    # Check stop loss (use low to simulate intrabar)
                    if low <= open_trade.stop_loss:
                        open_trade.close(bar_date, open_trade.stop_loss, "closed_sl")
                        capital += open_trade.pnl
                        trades.append(open_trade)
                        open_trade = None

                    # Check target 2 (use high)
                    elif high >= open_trade.target_2:
                        open_trade.close(bar_date, open_trade.target_2, "closed_target")
                        capital += open_trade.pnl
                        trades.append(open_trade)
                        open_trade = None

                    # Force exit after MAX_HOLD_BARS
                    elif open_trade.bars_held >= self.MAX_HOLD_BARS:
                        open_trade.close(bar_date, close, "closed_profit" if close > open_trade.entry_price else "closed_loss")
                        capital += open_trade.pnl
                        trades.append(open_trade)
                        open_trade = None

                elif open_trade.direction == "SELL":
                    unrealized = (open_trade.entry_price - close) * open_trade.quantity
                    open_trade.max_favorable = max(open_trade.max_favorable, unrealized)
                    open_trade.max_adverse = min(open_trade.max_adverse, unrealized)

                    if high >= open_trade.stop_loss:
                        open_trade.close(bar_date, open_trade.stop_loss, "closed_sl")
                        capital += open_trade.pnl
                        trades.append(open_trade)
                        open_trade = None

                    elif low <= open_trade.target_2:
                        open_trade.close(bar_date, open_trade.target_2, "closed_target")
                        capital += open_trade.pnl
                        trades.append(open_trade)
                        open_trade = None

                    elif open_trade.bars_held >= self.MAX_HOLD_BARS:
                        open_trade.close(bar_date, close, "closed_profit" if close < open_trade.entry_price else "closed_loss")
                        capital += open_trade.pnl
                        trades.append(open_trade)
                        open_trade = None

            # ── Generate new signal if no open trade ───────
            if open_trade is None:
                # Use slice up to bar i to avoid lookahead
                slice_df = df.iloc[max(0, i - 100):i + 1]
                ind = self._extract_indicators(slice_df)

                if ind:
                    signal = signal_gen.generate(ticker, ind, str(bar_date))

                    if signal.signal in ("BUY", "SELL") and signal.confidence >= 0.35:
                        atr = ind.get("atr", close * 0.02)
                        open_trade = self._create_trade(
                            ticker=ticker,
                            direction=signal.signal,
                            entry_price=close,
                            entry_date=bar_date,
                            atr=atr,
                            capital=capital,
                            strategy=strategy_name,
                        )

            equity_curve.append(capital)

        # Close any remaining open trade at last price
        if open_trade:
            last = df.iloc[-1]
            open_trade.close(
                last.get("Date", last.name),
                float(last["Close"]),
                "closed_profit" if float(last["Close"]) > open_trade.entry_price else "closed_loss"
            )
            capital += open_trade.pnl
            trades.append(open_trade)
            equity_curve.append(capital)

        return self._compute_metrics(
            ticker=ticker,
            strategy_name=strategy_name,
            trades=trades,
            equity_curve=equity_curve,
            df=df,
            warmup_bars=warmup_bars,
        )

    def _create_trade(
        self, ticker, direction, entry_price, entry_date,
        atr, capital, strategy
    ) -> Trade:
        """Create a Trade object with stop/target/sizing."""
        risk_budget = capital * self.max_risk_pct

        if direction == "BUY":
            stop_loss = round(entry_price - self.atr_multiplier * atr, 2)
            risk_per = entry_price - stop_loss
            if risk_per <= 0:
                risk_per = entry_price * 0.02
            quantity = max(1, int(risk_budget / risk_per))
            target_1 = round(entry_price + risk_per * 1.5, 2)
            target_2 = round(entry_price + risk_per * self.rr_ratio, 2)
        else:
            stop_loss = round(entry_price + self.atr_multiplier * atr, 2)
            risk_per = stop_loss - entry_price
            if risk_per <= 0:
                risk_per = entry_price * 0.02
            quantity = max(1, int(risk_budget / risk_per))
            target_1 = round(entry_price - risk_per * 1.5, 2)
            target_2 = round(entry_price - risk_per * self.rr_ratio, 2)

        return Trade(
            ticker=ticker,
            direction=direction,
            entry_date=entry_date,
            entry_price=entry_price,
            stop_loss=stop_loss,
            target_1=target_1,
            target_2=target_2,
            quantity=quantity,
            strategy=strategy,
        )

    @staticmethod
    def _extract_indicators(slice_df: pd.DataFrame) -> dict | None:
        """Extract latest indicator values from a raw OHLCV slice."""
        from analysis.indicators import IndicatorEngine
        try:
            # Always recompute from raw OHLCV to avoid stale/duplicate indicator columns
            raw = slice_df[["Open", "High", "Low", "Close", "Volume"]].copy()
            raw = raw.astype(float)
            enriched = IndicatorEngine.add_all(raw)
            return IndicatorEngine.get_latest_values(enriched)
        except Exception:
            return None

    def _compute_metrics(
        self,
        ticker: str,
        strategy_name: str,
        trades: list[Trade],
        equity_curve: list[float],
        df: pd.DataFrame,
        warmup_bars: int,
    ) -> BacktestResult:
        """Compute all performance metrics from trade list and equity curve."""
        if not trades:
            return BacktestResult(
                ticker=ticker,
                strategy=strategy_name,
                start_date=str(df.iloc[warmup_bars].get("Date", "")),
                end_date=str(df.iloc[-1].get("Date", "")),
                initial_capital=self.initial_capital,
                final_capital=self.initial_capital,
                equity_curve=equity_curve,
            )

        pnls = [t.pnl for t in trades if t.pnl is not None]
        wins = [p for p in pnls if p > 0]
        losses = [p for p in pnls if p <= 0]

        total_pnl = sum(pnls)
        final_capital = self.initial_capital + total_pnl
        total_return_pct = (total_pnl / self.initial_capital) * 100

        win_rate = len(wins) / len(pnls) * 100 if pnls else 0
        avg_win = float(np.mean(wins)) if wins else 0
        avg_loss = float(np.mean(losses)) if losses else 0
        profit_factor = (
            abs(sum(wins)) / abs(sum(losses))
            if losses and sum(losses) != 0
            else float("inf")
        )

        # Sharpe Ratio (annualized, daily returns assumed)
        eq = np.array(equity_curve, dtype=float)
        daily_returns = np.diff(eq) / eq[:-1]
        if len(daily_returns) > 1 and daily_returns.std() > 0:
            sharpe = (daily_returns.mean() / daily_returns.std()) * np.sqrt(252)
        else:
            sharpe = 0.0

        # Sortino Ratio (uses downside deviation)
        downside = daily_returns[daily_returns < 0]
        if len(downside) > 1 and downside.std() > 0:
            sortino = (daily_returns.mean() / downside.std()) * np.sqrt(252)
        else:
            sortino = 0.0

        # Max Drawdown
        peak = eq[0]
        max_dd = 0.0
        for val in eq:
            if val > peak:
                peak = val
            dd = peak - val
            if dd > max_dd:
                max_dd = dd
        max_dd_pct = (max_dd / self.initial_capital) * 100

        avg_bars = float(np.mean([t.bars_held for t in trades]))

        return BacktestResult(
            ticker=ticker,
            strategy=strategy_name,
            start_date=str(df.iloc[warmup_bars].get("Date", "")),
            end_date=str(df.iloc[-1].get("Date", "")),
            initial_capital=self.initial_capital,
            final_capital=final_capital,
            total_trades=len(trades),
            winning_trades=len(wins),
            losing_trades=len(losses),
            win_rate=win_rate,
            total_pnl=total_pnl,
            total_return_pct=total_return_pct,
            avg_win=avg_win,
            avg_loss=avg_loss,
            profit_factor=profit_factor,
            sharpe_ratio=sharpe,
            sortino_ratio=sortino,
            max_drawdown=max_dd,
            max_drawdown_pct=max_dd_pct,
            avg_bars_held=avg_bars,
            best_trade=max(pnls),
            worst_trade=min(pnls),
            trades=trades,
            equity_curve=equity_curve,
        )
