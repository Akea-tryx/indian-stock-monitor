"""
analysis/signals.py
Version 1: Basic Buy / Sell / Hold signal generation.
Signal logic: multi-factor scoring system (not single-indicator).
Each factor votes, majority rules, confidence = vote ratio.
"""
from dataclasses import dataclass, field
from typing import Literal

from config.settings import config
from utils.logger import get_logger

logger = get_logger("analysis.signals")

SignalType = Literal["BUY", "SELL", "HOLD"]


@dataclass
class Signal:
    ticker: str
    signal: SignalType
    confidence: float          # 0.0 – 1.0
    score: float               # raw score: positive = bullish
    reasons: list[str]         # human-readable explanations
    indicators: dict           # raw indicator snapshot
    price: float
    timestamp: str

    def to_dict(self) -> dict:
        return {
            "ticker": self.ticker,
            "signal": self.signal,
            "confidence": self.confidence,
            "score": self.score,
            "reasons": self.reasons,
            "price": self.price,
            "timestamp": self.timestamp,
        }

    def emoji(self) -> str:
        return {"BUY": "🟢", "SELL": "🔴", "HOLD": "🟡"}[self.signal]


class SignalGenerator:
    """
    Generates a composite Buy/Sell/Hold signal by scoring multiple
    technical factors independently. Each factor returns a score
    in the range [-1.0, +1.0]:
      +1.0 = strongly bullish
      -1.0 = strongly bearish
       0.0 = neutral

    Final signal:
      score > +0.3  → BUY
      score < -0.3  → SELL
      otherwise     → HOLD
    """

    BUY_THRESHOLD = 0.30
    SELL_THRESHOLD = -0.30

    def generate(self, ticker: str, indicators: dict, timestamp: str) -> Signal:
        """
        Main entry point. Takes indicator dict from IndicatorEngine.get_latest_values().
        Returns a Signal object.
        """
        scores = []
        reasons = []

        # ── Factor 1: RSI ──────────────────────────────────────
        rsi_score, rsi_reasons = self._score_rsi(indicators)
        scores.append(("RSI", rsi_score, 1.5))  # weight 1.5
        reasons.extend(rsi_reasons)

        # ── Factor 2: Moving Average Alignment ─────────────────
        ma_score, ma_reasons = self._score_moving_averages(indicators)
        scores.append(("MA", ma_score, 2.0))   # weight 2.0 (trend direction)
        reasons.extend(ma_reasons)

        # ── Factor 3: MACD ─────────────────────────────────────
        macd_score, macd_reasons = self._score_macd(indicators)
        scores.append(("MACD", macd_score, 1.5))
        reasons.extend(macd_reasons)

        # ── Factor 4: Volume Confirmation ──────────────────────
        vol_score, vol_reasons = self._score_volume(indicators)
        scores.append(("Volume", vol_score, 1.0))
        reasons.extend(vol_reasons)

        # ── Factor 5: Bollinger Band Position ──────────────────
        bb_score, bb_reasons = self._score_bollinger(indicators)
        scores.append(("BB", bb_score, 1.0))
        reasons.extend(bb_reasons)

        # ── Factor 6: ADX (Trend Strength) ─────────────────────
        adx_score, adx_reasons = self._score_adx(indicators)
        scores.append(("ADX", adx_score, 1.2))
        reasons.extend(adx_reasons)

        # ── Weighted Composite Score ────────────────────────────
        total_weight = sum(w for _, _, w in scores)
        composite = sum(s * w for _, s, w in scores) / total_weight

        # ── Determine Signal ────────────────────────────────────
        if composite >= self.BUY_THRESHOLD:
            signal: SignalType = "BUY"
        elif composite <= self.SELL_THRESHOLD:
            signal = "SELL"
        else:
            signal = "HOLD"

        # Confidence: how far from 0 (normalized to 0–1)
        confidence = min(abs(composite) / 0.7, 1.0)

        logger.info(
            f"{ticker} | Signal={signal} | Score={composite:.3f} | "
            f"Confidence={confidence:.2f}"
        )

        return Signal(
            ticker=ticker,
            signal=signal,
            confidence=round(confidence, 3),
            score=round(composite, 4),
            reasons=reasons,
            indicators=indicators,
            price=indicators.get("close", 0),
            timestamp=timestamp,
        )

    # ── Scoring Factors ───────────────────────────────────────────

    def _score_rsi(self, ind: dict) -> tuple[float, list[str]]:
        rsi = ind.get("rsi", 50)
        reasons = []

        if rsi <= 25:
            score = 1.0
            reasons.append(f"RSI extremely oversold ({rsi:.1f}) — strong reversal zone")
        elif rsi <= config.RSI_OVERSOLD:
            score = 0.7
            reasons.append(f"RSI oversold ({rsi:.1f}) — potential bounce")
        elif rsi >= 75:
            score = -1.0
            reasons.append(f"RSI extremely overbought ({rsi:.1f}) — reversal risk")
        elif rsi >= config.RSI_OVERBOUGHT:
            score = -0.6
            reasons.append(f"RSI overbought ({rsi:.1f}) — caution on longs")
        elif 45 <= rsi <= 55:
            score = 0.0
            reasons.append(f"RSI neutral ({rsi:.1f})")
        elif rsi > 55:
            score = 0.3
            reasons.append(f"RSI bullish range ({rsi:.1f})")
        else:
            score = -0.2
            reasons.append(f"RSI bearish range ({rsi:.1f})")

        return score, reasons

    def _score_moving_averages(self, ind: dict) -> tuple[float, list[str]]:
        close = ind.get("close", 0)
        ema20 = ind.get("ema_20", 0)
        ema50 = ind.get("ema_50", 0)
        ema200 = ind.get("ema_200", 0)
        reasons = []

        if not all([close, ema20, ema50, ema200]):
            return 0.0, ["Insufficient data for MA analysis"]

        bullish_signals = 0
        bearish_signals = 0

        # Price vs EMA20
        if close > ema20:
            bullish_signals += 1
        else:
            bearish_signals += 1

        # Price vs EMA50
        if close > ema50:
            bullish_signals += 1
        else:
            bearish_signals += 1

        # Price vs EMA200 (long-term trend)
        if close > ema200:
            bullish_signals += 1
            reasons.append("Price above EMA200 — long-term uptrend")
        else:
            bearish_signals += 1
            reasons.append("Price below EMA200 — long-term downtrend")

        # EMA alignment (20 > 50 > 200 = perfect bull)
        if ema20 > ema50 > ema200:
            bullish_signals += 1
            reasons.append("EMA20 > EMA50 > EMA200 — bullish alignment")
        elif ema20 < ema50 < ema200:
            bearish_signals += 1
            reasons.append("EMA20 < EMA50 < EMA200 — bearish alignment")

        # Golden/Death Cross proximity (EMA20 vs EMA50)
        ema_gap_pct = abs(ema20 - ema50) / ema50 * 100
        if ema_gap_pct < 0.3:
            if ema20 > ema50:
                reasons.append("Near Golden Cross (EMA20 crossing above EMA50)")
            else:
                reasons.append("Near Death Cross (EMA20 crossing below EMA50)")

        total = bullish_signals + bearish_signals
        score = (bullish_signals - bearish_signals) / total if total > 0 else 0
        return score, reasons

    def _score_macd(self, ind: dict) -> tuple[float, list[str]]:
        macd = ind.get("macd", 0)
        signal_line = ind.get("macd_signal", 0)
        hist = ind.get("macd_hist", 0)
        prev_hist = ind.get("macd_hist_prev", 0)
        reasons = []

        score = 0.0

        # MACD above/below signal line
        if macd > signal_line:
            score += 0.4
            reasons.append("MACD above signal line — bullish momentum")
        else:
            score -= 0.4
            reasons.append("MACD below signal line — bearish momentum")

        # Histogram expanding/contracting
        if hist > 0 and hist > prev_hist:
            score += 0.3
            reasons.append("MACD histogram expanding (bullish momentum building)")
        elif hist < 0 and hist < prev_hist:
            score -= 0.3
            reasons.append("MACD histogram expanding bearish")
        elif hist > 0 and hist < prev_hist:
            score += 0.1
            reasons.append("MACD positive but momentum slowing")

        # Zero-line position
        if macd > 0:
            score += 0.2
        else:
            score -= 0.2

        return max(-1.0, min(1.0, score)), reasons

    def _score_volume(self, ind: dict) -> tuple[float, list[str]]:
        """Volume confirms or contradicts price move."""
        vol_ratio = ind.get("volume_ratio", 1.0)
        close = ind.get("close", 0)
        open_price = ind.get("open", 0)
        reasons = []

        is_up_candle = close > open_price
        is_spike = vol_ratio >= config.VOLUME_SPIKE_MULTIPLIER

        if is_spike and is_up_candle:
            score = 0.8
            reasons.append(f"High volume ({vol_ratio:.1f}x avg) on up move — strong buying")
        elif is_spike and not is_up_candle:
            score = -0.8
            reasons.append(f"High volume ({vol_ratio:.1f}x avg) on down move — strong selling")
        elif vol_ratio < 0.5:
            score = -0.2
            reasons.append(f"Very low volume ({vol_ratio:.1f}x avg) — weak conviction")
        else:
            score = 0.0
            reasons.append(f"Normal volume ({vol_ratio:.1f}x avg)")

        return score, reasons

    def _score_bollinger(self, ind: dict) -> tuple[float, list[str]]:
        """Bollinger Band %B position and squeeze detection."""
        pctb = ind.get("bb_pctb", 0.5)
        bb_width = ind.get("bb_width", 0.05)
        reasons = []

        # %B position
        if pctb > 1.0:
            score = -0.7
            reasons.append("Price above upper BB — overbought / potential reversal")
        elif pctb < 0.0:
            score = 0.7
            reasons.append("Price below lower BB — oversold / potential bounce")
        elif pctb > 0.8:
            score = -0.3
            reasons.append("Price near upper BB")
        elif pctb < 0.2:
            score = 0.3
            reasons.append("Price near lower BB")
        else:
            score = 0.0
            reasons.append(f"Price mid-range in BBands ({pctb:.2f})")

        # Bollinger Squeeze (width < 2% = volatility contraction → breakout likely)
        if bb_width < 0.02:
            reasons.append("⚡ Bollinger Squeeze detected — breakout incoming")

        return score, reasons

    def _score_adx(self, ind: dict) -> tuple[float, list[str]]:
        """ADX: trend strength. High ADX amplifies directional signal."""
        adx = ind.get("adx", 20)
        di_plus = ind.get("di_plus", 0)
        di_minus = ind.get("di_minus", 0)
        reasons = []

        if adx >= 30:
            trend_strength = "strong"
            # Amplify direction signal
            if di_plus > di_minus:
                score = 0.6
                reasons.append(f"ADX={adx:.1f} — strong uptrend (+DI > -DI)")
            else:
                score = -0.6
                reasons.append(f"ADX={adx:.1f} — strong downtrend (-DI > +DI)")
        elif adx >= 20:
            if di_plus > di_minus:
                score = 0.3
                reasons.append(f"ADX={adx:.1f} — moderate uptrend")
            else:
                score = -0.3
                reasons.append(f"ADX={adx:.1f} — moderate downtrend")
        else:
            score = 0.0
            reasons.append(f"ADX={adx:.1f} — ranging / weak trend")

        return score, reasons
