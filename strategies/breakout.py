"""
strategies/breakout.py
Breakout detection with false-breakout rejection filters.

Breakout conditions:
1. Price closes above resistance OR below support
2. Volume spike confirms the move (volume_ratio >= 1.5x)
3. Momentum confirmation (RSI not in opposite extreme)
4. Minimum body size (no doji breakouts)
"""
import pandas as pd
import numpy as np

from config.settings import config
from utils.logger import get_logger

logger = get_logger("strategies.breakout")


class BreakoutDetector:
    """
    Detects confirmed breakouts from S/R levels.
    
    False Breakout Filters:
    - Volume must confirm (spike required)
    - Candle body must be >60% of range (no weak candles)
    - RSI must not contradict direction
    - Close must be beyond level, not just wick
    """

    def __init__(
        self,
        volume_multiplier: float = config.VOLUME_SPIKE_MULTIPLIER,
        confirm_candles: int = config.BREAKOUT_CONFIRM_CANDLES,
        min_body_pct: float = 0.60,
    ):
        self.volume_multiplier = volume_multiplier
        self.confirm_candles = confirm_candles
        self.min_body_pct = min_body_pct

    def detect(
        self,
        df: pd.DataFrame,
        sr_data: dict,
        indicators: dict,
    ) -> dict:
        """
        Analyze for breakout conditions.
        
        Returns:
            dict with:
                breakout_type: 'bullish', 'bearish', or None
                confirmed: bool (passed all filters)
                level_broken: float
                rejection_reasons: list[str] (why not confirmed)
                quality_score: 0.0–1.0
        """
        result = {
            "breakout_type": None,
            "confirmed": False,
            "level_broken": None,
            "rejection_reasons": [],
            "quality_score": 0.0,
            "details": {},
        }

        if len(df) < 5:
            result["rejection_reasons"].append("Insufficient data")
            return result

        latest = df.iloc[-1]
        close = float(latest["Close"])
        open_p = float(latest["Open"])
        high = float(latest["High"])
        low = float(latest["Low"])
        body = abs(close - open_p)
        candle_range = high - low if high != low else 0.001

        nearest_resistance = sr_data.get("nearest_resistance", float("inf"))
        nearest_support = sr_data.get("nearest_support", 0)
        rsi = indicators.get("rsi", 50)
        vol_ratio = indicators.get("volume_ratio", 1.0)

        # ── Bullish Breakout Check ─────────────────────────────
        if close > nearest_resistance:
            result["breakout_type"] = "bullish"
            result["level_broken"] = nearest_resistance
            quality_scores = []
            rejections = []

            # Filter 1: Close must be above level (not just wick)
            if close > nearest_resistance:
                quality_scores.append(1.0)
            else:
                rejections.append("Close did not confirm breakout (only wick above)")

            # Filter 2: Volume spike
            if vol_ratio >= self.volume_multiplier:
                quality_scores.append(1.0)
                result["details"]["volume_confirmed"] = True
            else:
                quality_scores.append(0.3)
                rejections.append(
                    f"Weak volume ({vol_ratio:.1f}x, need {self.volume_multiplier}x) "
                    "— potential false breakout"
                )

            # Filter 3: Candle body strength
            body_pct = body / candle_range
            if body_pct >= self.min_body_pct:
                quality_scores.append(1.0)
            else:
                quality_scores.append(0.4)
                rejections.append(
                    f"Weak candle body ({body_pct:.0%}) — indecisive move"
                )

            # Filter 4: RSI not overbought (for bullish breakout)
            if rsi <= 75:
                quality_scores.append(1.0)
            else:
                quality_scores.append(0.5)
                rejections.append(f"RSI overbought ({rsi:.1f}) — late entry risk")

            # Filter 5: Candle is green (bullish)
            if close > open_p:
                quality_scores.append(1.0)
            else:
                quality_scores.append(0.2)
                rejections.append("Red candle on breakout — bearish divergence")

            result["quality_score"] = float(np.mean(quality_scores))
            result["confirmed"] = len(rejections) == 0 and result["quality_score"] >= 0.8
            result["rejection_reasons"] = rejections

        # ── Bearish Breakdown Check ────────────────────────────
        elif close < nearest_support:
            result["breakout_type"] = "bearish"
            result["level_broken"] = nearest_support
            quality_scores = []
            rejections = []

            # Filter 1: Close below level
            if close < nearest_support:
                quality_scores.append(1.0)

            # Filter 2: Volume spike
            if vol_ratio >= self.volume_multiplier:
                quality_scores.append(1.0)
                result["details"]["volume_confirmed"] = True
            else:
                quality_scores.append(0.3)
                rejections.append(
                    f"Weak volume ({vol_ratio:.1f}x) — potential fake breakdown"
                )

            # Filter 3: Body strength
            body_pct = body / candle_range
            if body_pct >= self.min_body_pct:
                quality_scores.append(1.0)
            else:
                quality_scores.append(0.4)
                rejections.append(f"Weak body ({body_pct:.0%})")

            # Filter 4: RSI not oversold
            if rsi >= 25:
                quality_scores.append(1.0)
            else:
                quality_scores.append(0.5)
                rejections.append(f"RSI oversold ({rsi:.1f}) — bounce risk")

            # Filter 5: Red candle
            if close < open_p:
                quality_scores.append(1.0)
            else:
                quality_scores.append(0.2)
                rejections.append("Green candle on breakdown — suspicious")

            result["quality_score"] = float(np.mean(quality_scores))
            result["confirmed"] = len(rejections) == 0 and result["quality_score"] >= 0.8
            result["rejection_reasons"] = rejections

        return result


class TrendAnalyzer:
    """
    Multi-timeframe trend analysis.
    
    Timeframes:
    - Short-term: EMA20 direction (5-day slope)
    - Medium-term: EMA50 direction (20-day slope)
    - Long-term: EMA200 direction (50-day slope) + price position
    """

    @staticmethod
    def analyze(df: pd.DataFrame, indicators: dict) -> dict:
        """
        Determine trend across multiple timeframes.
        
        Returns:
            dict with trend classifications and confluence score
        """
        if len(df) < 50:
            return {"error": "Insufficient data for trend analysis"}

        close = indicators.get("close", 0)
        ema20 = indicators.get("ema_20", 0)
        ema50 = indicators.get("ema_50", 0)
        ema200 = indicators.get("ema_200", 0)
        adx = indicators.get("adx", 0)

        # Calculate EMA slopes (5-period rate of change)
        ema20_series = df.get(f"EMA_{config.EMA_SHORT}", pd.Series())
        ema50_series = df.get(f"EMA_{config.EMA_MEDIUM}", pd.Series())

        short_slope = TrendAnalyzer._slope(ema20_series, periods=5)
        medium_slope = TrendAnalyzer._slope(ema50_series, periods=20)

        # Trend classifications
        short_trend = (
            "uptrend" if short_slope > 0.001 else
            "downtrend" if short_slope < -0.001 else
            "sideways"
        )
        medium_trend = (
            "uptrend" if medium_slope > 0.0005 else
            "downtrend" if medium_slope < -0.0005 else
            "sideways"
        )
        long_trend = (
            "uptrend" if close > ema200 else "downtrend"
        )

        # Market regime
        if adx >= 25:
            if close > ema50 > ema200:
                regime = "trending_bullish"
            elif close < ema50 < ema200:
                regime = "trending_bearish"
            else:
                regime = "trending_mixed"
        else:
            regime = "ranging"

        # Trend alignment score (all pointing same direction)
        trends = [short_trend, medium_trend, long_trend]
        bull_count = trends.count("uptrend")
        bear_count = trends.count("downtrend")
        alignment = (bull_count - bear_count) / 3  # -1 to +1

        return {
            "short_term": short_trend,       # days
            "medium_term": medium_trend,      # weeks
            "long_term": long_trend,          # months
            "regime": regime,
            "alignment_score": round(alignment, 3),  # +1=all bull, -1=all bear
            "adx": adx,
            "ema_structure": {
                "ema20_above_50": ema20 > ema50,
                "ema50_above_200": ema50 > ema200,
                "price_above_200": close > ema200,
            },
        }

    @staticmethod
    def _slope(series: pd.Series, periods: int = 5) -> float:
        """Calculate normalized slope of a series over last N periods."""
        if len(series) < periods + 1:
            return 0.0
        recent = series.dropna().iloc[-periods:]
        if len(recent) < 2:
            return 0.0
        first = float(recent.iloc[0])
        last = float(recent.iloc[-1])
        if first == 0:
            return 0.0
        return (last - first) / (first * periods)  # per-period rate
