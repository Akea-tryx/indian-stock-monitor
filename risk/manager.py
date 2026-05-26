"""
risk/manager.py
Risk management: position sizing, stop-loss, take-profit levels.

Risk model:
- Fixed fractional: risk 2% of capital per trade
- Stop-loss: 1.5x ATR below entry (for longs)
- Target 1: 1.5x risk (1:1.5 R/R minimum)
- Target 2: 3.0x risk (1:3 R/R optimal)
"""
from dataclasses import dataclass

from config.settings import config
from utils.logger import get_logger

logger = get_logger("risk.manager")


@dataclass
class TradeSetup:
    """Complete trade setup with all levels and sizing."""
    ticker: str
    direction: str               # 'BUY' or 'SELL'
    entry: float
    stop_loss: float
    target_1: float
    target_2: float
    risk_amount: float           # ₹ amount at risk
    reward_1: float              # ₹ reward at T1
    reward_2: float              # ₹ reward at T2
    rr_ratio_1: float            # R:R ratio for T1
    rr_ratio_2: float            # R:R ratio for T2
    quantity: int                # shares to buy
    capital_required: float      # total capital for position
    capital: float               # account capital used for sizing
    stop_loss_pct: float         # stop as % from entry
    target_1_pct: float          # T1 as % from entry
    atr_used: float              # ATR value used for stop calculation
    strategy: str                # strategy name
    confidence: float

    def to_dict(self) -> dict:
        return {
            "ticker": self.ticker,
            "direction": self.direction,
            "entry": self.entry,
            "stop_loss": self.stop_loss,
            "target_1": self.target_1,
            "target_2": self.target_2,
            "risk_amount": self.risk_amount,
            "rr_ratio": self.rr_ratio_2,
            "quantity": self.quantity,
            "capital_required": self.capital_required,
            "capital": self.capital,
            "stop_loss_pct": self.stop_loss_pct,
            "target_1_pct": self.target_1_pct,
            "strategy": self.strategy,
            "confidence": self.confidence,
        }


class RiskManager:
    """
    Calculates position sizing and trade levels.
    
    Core principle: Preserve capital first.
    Never risk more than MAX_RISK_PCT of total capital on a single trade.
    """

    def __init__(
        self,
        capital: float = config.DEFAULT_CAPITAL,
        max_risk_pct: float = config.MAX_RISK_PCT,
        atr_multiplier: float = config.ATR_STOP_MULTIPLIER,
        min_rr_ratio: float = config.DEFAULT_RR_RATIO,
    ):
        self.capital = capital
        self.max_risk_pct = max_risk_pct / 100.0  # e.g., 2% → 0.02
        self.atr_multiplier = atr_multiplier
        self.min_rr_ratio = min_rr_ratio

    def calculate_long_setup(
        self,
        ticker: str,
        entry: float,
        atr: float,
        strategy: str = "Technical",
        confidence: float = 0.5,
        nearest_support: float = None,
        nearest_resistance: float = None,
    ) -> TradeSetup:
        """
        Calculate complete long (BUY) trade setup.
        
        Stop loss strategy:
        1. Primary: 1.5x ATR below entry
        2. Override: Use nearest support if tighter than ATR stop
        
        Args:
            ticker: NSE ticker
            entry: Entry price
            atr: Current ATR value
            strategy: Name of triggering strategy
            confidence: Signal confidence (0–1)
            nearest_support: Nearest S/R support level
            nearest_resistance: Nearest resistance (for target)
        """
        # ── Stop Loss ──────────────────────────────────────────
        atr_stop = entry - (self.atr_multiplier * atr)

        if nearest_support and nearest_support > atr_stop:
            # Use just below support (tighter stop = better R/R)
            stop_loss = nearest_support * 0.995  # 0.5% below support
        else:
            stop_loss = atr_stop

        stop_loss = round(stop_loss, 2)

        # ── Risk per share ─────────────────────────────────────
        risk_per_share = entry - stop_loss
        if risk_per_share <= 0:
            logger.warning(f"Invalid stop_loss {stop_loss} >= entry {entry}")
            risk_per_share = entry * 0.02  # fallback: 2% stop

        # ── Position Sizing ────────────────────────────────────
        total_risk_budget = self.capital * self.max_risk_pct
        quantity = int(total_risk_budget / risk_per_share)
        quantity = max(1, quantity)

        capital_required = quantity * entry
        actual_risk = quantity * risk_per_share

        # ── Targets ────────────────────────────────────────────
        # T1: minimum R/R = 1.5
        target_1 = round(entry + (risk_per_share * 1.5), 2)

        # T2: Use resistance level if available and attractive, else 3x risk
        if nearest_resistance and nearest_resistance > target_1:
            # Check if resistance gives good R/R
            potential_reward = nearest_resistance - entry
            if potential_reward / risk_per_share >= 2.0:
                target_2 = round(nearest_resistance * 0.995, 2)  # just below resistance
            else:
                target_2 = round(entry + (risk_per_share * 3.0), 2)
        else:
            target_2 = round(entry + (risk_per_share * 3.0), 2)

        reward_1 = quantity * (target_1 - entry)
        reward_2 = quantity * (target_2 - entry)
        rr_1 = (target_1 - entry) / risk_per_share
        rr_2 = (target_2 - entry) / risk_per_share

        return TradeSetup(
            ticker=ticker,
            direction="BUY",
            entry=round(entry, 2),
            stop_loss=stop_loss,
            target_1=target_1,
            target_2=target_2,
            risk_amount=round(actual_risk, 2),
            reward_1=round(reward_1, 2),
            reward_2=round(reward_2, 2),
            rr_ratio_1=round(rr_1, 2),
            rr_ratio_2=round(rr_2, 2),
            quantity=quantity,
            capital_required=round(capital_required, 2),
            capital=self.capital,
            stop_loss_pct=round((entry - stop_loss) / entry * 100, 2),
            target_1_pct=round((target_1 - entry) / entry * 100, 2),
            atr_used=round(atr, 2),
            strategy=strategy,
            confidence=confidence,
        )

    def calculate_short_setup(
        self,
        ticker: str,
        entry: float,
        atr: float,
        strategy: str = "Technical",
        confidence: float = 0.5,
        nearest_support: float = None,
        nearest_resistance: float = None,
    ) -> TradeSetup:
        """
        Calculate complete short (SELL) trade setup.
        Note: For Indian equities, shorting is via F&O or intraday only.
        """
        # Stop above entry
        atr_stop = entry + (self.atr_multiplier * atr)

        if nearest_resistance and nearest_resistance < atr_stop:
            stop_loss = nearest_resistance * 1.005  # just above resistance
        else:
            stop_loss = atr_stop

        stop_loss = round(stop_loss, 2)
        risk_per_share = stop_loss - entry
        if risk_per_share <= 0:
            risk_per_share = entry * 0.02

        total_risk_budget = self.capital * self.max_risk_pct
        quantity = int(total_risk_budget / risk_per_share)
        quantity = max(1, quantity)

        capital_required = quantity * entry
        actual_risk = quantity * risk_per_share

        target_1 = round(entry - (risk_per_share * 1.5), 2)

        if nearest_support and nearest_support < target_1:
            potential_reward = entry - nearest_support
            if potential_reward / risk_per_share >= 2.0:
                target_2 = round(nearest_support * 1.005, 2)
            else:
                target_2 = round(entry - (risk_per_share * 3.0), 2)
        else:
            target_2 = round(entry - (risk_per_share * 3.0), 2)

        reward_1 = quantity * (entry - target_1)
        reward_2 = quantity * (entry - target_2)
        rr_1 = (entry - target_1) / risk_per_share
        rr_2 = (entry - target_2) / risk_per_share

        return TradeSetup(
            ticker=ticker,
            direction="SELL",
            entry=round(entry, 2),
            stop_loss=stop_loss,
            target_1=target_1,
            target_2=target_2,
            risk_amount=round(actual_risk, 2),
            reward_1=round(reward_1, 2),
            reward_2=round(reward_2, 2),
            rr_ratio_1=round(rr_1, 2),
            rr_ratio_2=round(rr_2, 2),
            quantity=quantity,
            capital_required=round(capital_required, 2),
            capital=self.capital,
            stop_loss_pct=round((stop_loss - entry) / entry * 100, 2),
            target_1_pct=round((entry - target_1) / entry * 100, 2),
            atr_used=round(atr, 2),
            strategy=strategy,
            confidence=confidence,
        )

    def validate_rr(self, setup: TradeSetup) -> bool:
        """Returns True if setup meets minimum R/R requirement."""
        return setup.rr_ratio_2 >= self.min_rr_ratio

    def get_summary(self) -> dict:
        """Return risk parameters."""
        return {
            "capital": self.capital,
            "max_risk_pct": self.max_risk_pct * 100,
            "max_risk_amount": self.capital * self.max_risk_pct,
            "atr_multiplier": self.atr_multiplier,
            "min_rr_ratio": self.min_rr_ratio,
        }
