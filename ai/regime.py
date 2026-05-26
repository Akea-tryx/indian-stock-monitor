"""
ai/regime.py
Market Regime Detection — classifies market conditions to allow
the strategy engine to adapt its behavior dynamically.

Regimes:
1. Strong Trend Up    — high ADX, price > all EMAs, EMAs aligned up
2. Strong Trend Down  — high ADX, price < all EMAs, EMAs aligned down
3. Weak Uptrend       — moderate ADX, mixed EMA structure
4. Weak Downtrend     — moderate ADX, mixed bearish structure
5. Ranging            — low ADX, price oscillating around EMAs
6. High Volatility    — ATR > 2x normal, any direction
7. Breakout Watch     — Bollinger squeeze + ADX rising
"""
import numpy as np
import pandas as pd
from dataclasses import dataclass

from config.settings import config
from utils.logger import get_logger

logger = get_logger("ai.regime")


REGIME_LABELS = {
    "strong_uptrend":    "📈 Strong Uptrend",
    "strong_downtrend":  "📉 Strong Downtrend",
    "weak_uptrend":      "↗️  Weak Uptrend",
    "weak_downtrend":    "↘️  Weak Downtrend",
    "ranging":           "↔️  Ranging / Sideways",
    "high_volatility":   "⚡ High Volatility",
    "breakout_watch":    "🔭 Breakout Watch",
}

# Per-regime strategy adjustments
REGIME_ADJUSTMENTS = {
    "strong_uptrend": {
        "rsi_oversold_adj": +5,        # raise oversold threshold (momentum)
        "rsi_overbought_adj": +5,      # allow higher RSI
        "volume_mult_adj": -0.2,       # relax volume requirement
        "bias": "long_only",
        "description": "Trend-following mode. Take BUY signals, ignore SELL signals.",
    },
    "strong_downtrend": {
        "rsi_oversold_adj": -5,
        "rsi_overbought_adj": -5,
        "volume_mult_adj": -0.2,
        "bias": "short_only",
        "description": "Defensive mode. Avoid new longs. Short signals valid.",
    },
    "weak_uptrend": {
        "rsi_oversold_adj": 0,
        "rsi_overbought_adj": 0,
        "volume_mult_adj": 0,
        "bias": "slight_long",
        "description": "Normal signals valid. Prefer BUY, verify volume on SELL.",
    },
    "weak_downtrend": {
        "rsi_oversold_adj": 0,
        "rsi_overbought_adj": 0,
        "volume_mult_adj": 0,
        "bias": "slight_short",
        "description": "Normal signals valid. Prefer SELL, verify volume on BUY.",
    },
    "ranging": {
        "rsi_oversold_adj": -5,       # require deeper oversold for range buy
        "rsi_overbought_adj": +5,      # require higher overbought for range sell
        "volume_mult_adj": +0.3,       # require more volume confirmation
        "bias": "mean_reversion",
        "description": "Mean-reversion mode. Buy at support, sell at resistance.",
    },
    "high_volatility": {
        "rsi_oversold_adj": -5,
        "rsi_overbought_adj": +5,
        "volume_mult_adj": +0.5,       # require strong confirmation
        "bias": "reduce_size",
        "description": "Reduce position size by 50%. Wait for volatility normalization.",
    },
    "breakout_watch": {
        "rsi_oversold_adj": 0,
        "rsi_overbought_adj": 0,
        "volume_mult_adj": +0.5,       # require volume spike for breakout confirm
        "bias": "breakout",
        "description": "Bollinger squeeze detected. Prepare for breakout in either direction.",
    },
}


@dataclass
class RegimeResult:
    regime: str
    label: str
    confidence: float
    adjustments: dict
    description: str
    indicators: dict

    def to_dict(self) -> dict:
        return {
            "regime": self.regime,
            "label": self.label,
            "confidence": self.confidence,
            "bias": self.adjustments.get("bias", "neutral"),
            "description": self.description,
        }


class RegimeDetector:
    """
    Classifies current market regime using indicator combination.
    Returns regime label + strategy adjustments.
    """

    def detect(self, df: pd.DataFrame, indicators: dict) -> RegimeResult:
        """
        Detect regime from latest indicators + price structure.

        Args:
            df: OHLCV DataFrame with indicators (last 60+ bars)
            indicators: Latest indicator values dict

        Returns:
            RegimeResult with regime classification and adjustments
        """
        close = indicators.get("close", 0)
        ema20 = indicators.get("ema_20", 0)
        ema50 = indicators.get("ema_50", 0)
        ema200 = indicators.get("ema_200", 0)
        adx = indicators.get("adx", 0)
        atr_pct = indicators.get("atr_pct", 0)
        bb_width = indicators.get("bb_width", 0.05)

        # Historical average ATR% for comparison
        atr_series = df.get("ATR_Pct", pd.Series())
        avg_atr_pct = float(atr_series.mean()) if not atr_series.empty else atr_pct

        # ── Score each regime ──────────────────────────────────
        scores = {}

        # Strong uptrend
        scores["strong_uptrend"] = self._score_strong_uptrend(
            close, ema20, ema50, ema200, adx, indicators
        )

        # Strong downtrend
        scores["strong_downtrend"] = self._score_strong_downtrend(
            close, ema20, ema50, ema200, adx, indicators
        )

        # Ranging
        scores["ranging"] = self._score_ranging(adx, close, ema50, bb_width)

        # High volatility
        scores["high_volatility"] = self._score_high_volatility(
            atr_pct, avg_atr_pct
        )

        # Breakout watch (Bollinger squeeze)
        scores["breakout_watch"] = self._score_breakout_watch(
            bb_width, adx, indicators
        )

        # Weak trends (residual)
        if scores["strong_uptrend"] < 0.5 and close > ema50:
            scores["weak_uptrend"] = 0.5
        else:
            scores["weak_uptrend"] = 0.0

        if scores["strong_downtrend"] < 0.5 and close < ema50:
            scores["weak_downtrend"] = 0.5
        else:
            scores["weak_downtrend"] = 0.0

        # ── Pick highest scoring regime ────────────────────────
        best_regime = max(scores, key=scores.get)
        confidence = min(1.0, scores[best_regime])

        # Default to ranging if nothing is clear
        if confidence < 0.4:
            best_regime = "ranging"
            confidence = 0.4

        adjustments = REGIME_ADJUSTMENTS.get(best_regime, {})
        label = REGIME_LABELS.get(best_regime, best_regime)
        description = adjustments.get("description", "")

        logger.info(
            f"Regime: {best_regime} (conf={confidence:.2f}) | "
            f"ADX={adx:.1f} ATR%={atr_pct:.1f}"
        )

        return RegimeResult(
            regime=best_regime,
            label=label,
            confidence=round(confidence, 3),
            adjustments=adjustments,
            description=description,
            indicators={
                "adx": adx,
                "atr_pct": atr_pct,
                "bb_width": bb_width,
                "ema_aligned_up": ema20 > ema50 > ema200,
                "price_vs_ema200": "above" if close > ema200 else "below",
            },
        )

    @staticmethod
    def _score_strong_uptrend(close, ema20, ema50, ema200, adx, ind) -> float:
        score = 0.0
        if adx >= 30:
            score += 0.4
        elif adx >= 25:
            score += 0.2
        if ema20 > ema50 > ema200:
            score += 0.3
        if close > ema20:
            score += 0.2
        if ind.get("di_plus", 0) > ind.get("di_minus", 0):
            score += 0.1
        return score

    @staticmethod
    def _score_strong_downtrend(close, ema20, ema50, ema200, adx, ind) -> float:
        score = 0.0
        if adx >= 30:
            score += 0.4
        elif adx >= 25:
            score += 0.2
        if ema20 < ema50 < ema200:
            score += 0.3
        if close < ema20:
            score += 0.2
        if ind.get("di_minus", 0) > ind.get("di_plus", 0):
            score += 0.1
        return score

    @staticmethod
    def _score_ranging(adx, close, ema50, bb_width) -> float:
        score = 0.0
        if adx < 20:
            score += 0.5
        elif adx < 25:
            score += 0.3
        if bb_width < 0.04:
            score += 0.2
        if abs(close - ema50) / ema50 < 0.02:
            score += 0.2
        return score

    @staticmethod
    def _score_high_volatility(atr_pct, avg_atr_pct) -> float:
        if avg_atr_pct == 0:
            return 0.0
        ratio = atr_pct / avg_atr_pct
        if ratio >= 2.5:
            return 0.9
        elif ratio >= 2.0:
            return 0.7
        elif ratio >= 1.5:
            return 0.4
        return 0.0

    @staticmethod
    def _score_breakout_watch(bb_width, adx, ind) -> float:
        score = 0.0
        if bb_width < 0.025:
            score += 0.5
        elif bb_width < 0.035:
            score += 0.3
        if 15 <= adx <= 25:  # ADX rising from low = building pressure
            score += 0.3
        if 45 <= ind.get("rsi", 50) <= 55:  # RSI neutral = coiled
            score += 0.2
        return score
