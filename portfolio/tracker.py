"""
portfolio/tracker.py
Portfolio tracking: open positions, P&L, analytics.

Stores positions in a JSON file for persistence across runs.
Tracks: entry price, quantity, current price, unrealized P&L.
"""
import json
import os
from dataclasses import dataclass, asdict
from datetime import datetime
from typing import Optional

from config.settings import config
from utils.logger import get_logger

logger = get_logger("portfolio.tracker")

PORTFOLIO_FILE = "logs/portfolio.json"


@dataclass
class Position:
    """An open portfolio position."""
    ticker: str
    name: str
    direction: str        # BUY or SELL
    entry_price: float
    quantity: int
    stop_loss: float
    target_1: float
    target_2: float
    entry_date: str
    strategy: str
    current_price: float = 0.0
    unrealized_pnl: float = 0.0
    unrealized_pnl_pct: float = 0.0
    status: str = "open"   # open, partial, closed

    def update_price(self, current_price: float):
        self.current_price = current_price
        if self.direction == "BUY":
            self.unrealized_pnl = (current_price - self.entry_price) * self.quantity
        else:
            self.unrealized_pnl = (self.entry_price - current_price) * self.quantity
        self.unrealized_pnl_pct = (
            self.unrealized_pnl / (self.entry_price * self.quantity)
        ) * 100

    def risk_reward_current(self) -> float:
        """Current R/R based on live price vs entry/stop."""
        risk = abs(self.entry_price - self.stop_loss)
        if risk == 0:
            return 0
        if self.direction == "BUY":
            reward = self.current_price - self.entry_price
        else:
            reward = self.entry_price - self.current_price
        return reward / risk

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ClosedTrade:
    """A completed trade record."""
    ticker: str
    name: str
    direction: str
    entry_price: float
    exit_price: float
    quantity: int
    entry_date: str
    exit_date: str
    pnl: float
    pnl_pct: float
    exit_reason: str   # target_1, target_2, stop_loss, manual
    strategy: str

    def to_dict(self) -> dict:
        return asdict(self)


class PortfolioTracker:
    """
    Tracks open positions and closed trades.
    Persists state to a JSON file.
    Provides portfolio-level analytics.
    """

    def __init__(self, portfolio_file: str = PORTFOLIO_FILE):
        self.portfolio_file = portfolio_file
        os.makedirs(os.path.dirname(portfolio_file), exist_ok=True)
        self._data = self._load()

    # ── Position Management ───────────────────────────────────────

    def add_position(self, position: Position) -> bool:
        """Add a new open position."""
        if position.ticker in self._data["positions"]:
            logger.warning(f"Position already exists for {position.ticker}. Use update_position().")
            return False

        self._data["positions"][position.ticker] = position.to_dict()
        self._save()
        logger.info(
            f"Position added: {position.ticker} | {position.direction} | "
            f"₹{position.entry_price} × {position.quantity}"
        )
        return True

    def close_position(
        self,
        ticker: str,
        exit_price: float,
        exit_reason: str = "manual",
    ) -> Optional[ClosedTrade]:
        """Close an open position and move it to trade history."""
        if ticker not in self._data["positions"]:
            logger.warning(f"No open position for {ticker}")
            return None

        pos_dict = self._data["positions"].pop(ticker)
        pos = Position(**pos_dict)
        pos.update_price(exit_price)

        # Compute actual P&L with costs
        if pos.direction == "BUY":
            gross_pnl = (exit_price - pos.entry_price) * pos.quantity
        else:
            gross_pnl = (pos.entry_price - exit_price) * pos.quantity

        # Costs
        brokerage = 40.0
        stt = exit_price * 0.001 * pos.quantity
        slippage = pos.entry_price * 0.0005 * pos.quantity
        net_pnl = gross_pnl - brokerage - stt - slippage
        pnl_pct = net_pnl / (pos.entry_price * pos.quantity) * 100

        trade = ClosedTrade(
            ticker=ticker,
            name=pos.name,
            direction=pos.direction,
            entry_price=pos.entry_price,
            exit_price=exit_price,
            quantity=pos.quantity,
            entry_date=pos.entry_date,
            exit_date=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            pnl=round(net_pnl, 2),
            pnl_pct=round(pnl_pct, 2),
            exit_reason=exit_reason,
            strategy=pos.strategy,
        )

        self._data["trades"].append(trade.to_dict())
        self._save()

        logger.info(
            f"Position closed: {ticker} | {exit_reason} | "
            f"P&L: ₹{trade.pnl:+,.2f} ({trade.pnl_pct:+.2f}%)"
        )
        return trade

    def update_prices(self, prices: dict[str, float]):
        """Update current prices for all open positions."""
        for ticker, price in prices.items():
            if ticker in self._data["positions"]:
                pos_dict = self._data["positions"][ticker]
                pos = Position(**pos_dict)
                pos.update_price(price)
                self._data["positions"][ticker] = pos.to_dict()
        self._save()

    # ── Analytics ─────────────────────────────────────────────────

    def get_summary(self) -> dict:
        """Portfolio summary: positions, P&L, metrics."""
        positions = [
            Position(**p) for p in self._data["positions"].values()
        ]
        trades = self._data["trades"]

        total_unrealized = sum(p.unrealized_pnl for p in positions)
        total_realized = sum(t["pnl"] for t in trades)

        closed_pnls = [t["pnl"] for t in trades]
        wins = [p for p in closed_pnls if p > 0]
        losses = [p for p in closed_pnls if p <= 0]

        win_rate = len(wins) / len(closed_pnls) * 100 if closed_pnls else 0

        return {
            "open_positions": len(positions),
            "total_trades_closed": len(trades),
            "win_rate": round(win_rate, 1),
            "realized_pnl": round(total_realized, 2),
            "unrealized_pnl": round(total_unrealized, 2),
            "total_pnl": round(total_realized + total_unrealized, 2),
            "avg_win": round(sum(wins) / len(wins), 2) if wins else 0,
            "avg_loss": round(sum(losses) / len(losses), 2) if losses else 0,
            "positions": [
                {
                    "ticker": p.ticker,
                    "name": p.name,
                    "direction": p.direction,
                    "entry": p.entry_price,
                    "current": p.current_price,
                    "qty": p.quantity,
                    "unrealized": round(p.unrealized_pnl, 2),
                    "unrealized_pct": round(p.unrealized_pnl_pct, 2),
                    "current_rr": round(p.risk_reward_current(), 2),
                    "stop": p.stop_loss,
                    "t1": p.target_1,
                    "t2": p.target_2,
                }
                for p in positions
            ],
        }

    def print_portfolio(self):
        """Pretty-print current portfolio state."""
        summary = self.get_summary()
        print("\n" + "═" * 65)
        print("  PORTFOLIO TRACKER")
        print("═" * 65)
        print(
            f"  Open Positions: {summary['open_positions']} | "
            f"Closed Trades: {summary['total_trades_closed']}"
        )
        print(
            f"  Realized P&L:   ₹{summary['realized_pnl']:>10,.2f}  |  "
            f"Unrealized: ₹{summary['unrealized_pnl']:>10,.2f}"
        )
        print(
            f"  Total P&L:      ₹{summary['total_pnl']:>10,.2f}  |  "
            f"Win Rate: {summary['win_rate']:.1f}%"
        )

        if summary["positions"]:
            print("\n  OPEN POSITIONS:")
            print(f"  {'Ticker':<15} {'Dir':<5} {'Entry':>8} {'Now':>8} {'Qty':>6} {'Unreal':>10} {'R/R':>6}")
            print("  " + "─" * 60)
            for p in summary["positions"]:
                pnl_sym = "+" if p["unrealized"] >= 0 else ""
                print(
                    f"  {p['name']:<15} {p['direction']:<5} "
                    f"₹{p['entry']:>7,.2f} ₹{p['current']:>7,.2f} "
                    f"{p['qty']:>6} "
                    f"{pnl_sym}₹{p['unrealized']:>8,.0f} "
                    f"{p['current_rr']:>5.1f}R"
                )
        print("═" * 65 + "\n")

    # ── Persistence ───────────────────────────────────────────────

    def _load(self) -> dict:
        if os.path.exists(self.portfolio_file):
            try:
                with open(self.portfolio_file) as f:
                    return json.load(f)
            except Exception as e:
                logger.error(f"Portfolio load error: {e}")
        return {"positions": {}, "trades": []}

    def _save(self):
        try:
            with open(self.portfolio_file, "w") as f:
                json.dump(self._data, f, indent=2, default=str)
        except Exception as e:
            logger.error(f"Portfolio save error: {e}")
