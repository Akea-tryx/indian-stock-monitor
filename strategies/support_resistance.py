"""
strategies/support_resistance.py
Detects support and resistance levels from historical price data.

Method: Pivot point analysis + price clustering
- Swing high/low detection
- Level clustering (merge nearby levels within SR_ZONE_PCT)
- Level strength scoring (how many times tested)
"""
import numpy as np
import pandas as pd

from config.settings import config
from utils.logger import get_logger

logger = get_logger("strategies.sr")


class SupportResistance:
    """
    Identifies key support and resistance levels.
    
    Levels are detected from:
    1. Swing highs (resistance) and swing lows (support)
    2. Round number proximity
    3. Historical high/low of the lookback period
    """

    def __init__(
        self,
        lookback: int = config.SR_LOOKBACK,
        zone_pct: float = config.SR_ZONE_PCT,
        min_touches: int = 2,
    ):
        self.lookback = lookback
        self.zone_pct = zone_pct / 100.0  # convert to decimal
        self.min_touches = min_touches

    def detect(self, df: pd.DataFrame) -> dict:
        """
        Detect all S/R levels from the given DataFrame.
        
        Args:
            df: OHLCV DataFrame (uses last `lookback` rows)
        
        Returns:
            dict with:
                supports: list of {'level': float, 'strength': int, 'type': 'support'}
                resistances: list of {'level': float, 'strength': int, 'type': 'resistance'}
                nearest_support: float
                nearest_resistance: float
                current_price: float
        """
        if len(df) < self.lookback:
            logger.warning(f"Insufficient data: {len(df)} < {self.lookback}")
            data = df
        else:
            data = df.iloc[-self.lookback:].copy()

        current_price = float(data["Close"].iloc[-1])

        # Detect swing highs and lows
        swing_highs = self._find_swing_highs(data)
        swing_lows = self._find_swing_lows(data)

        # Add round numbers near current price (±15%)
        round_levels = self._get_round_numbers(current_price, pct_range=0.15)

        # Add period high/low
        period_high = float(data["High"].max())
        period_low = float(data["Low"].min())

        # Combine all potential levels
        all_resistance_candidates = swing_highs + [period_high] + [
            r for r in round_levels if r > current_price
        ]
        all_support_candidates = swing_lows + [period_low] + [
            r for r in round_levels if r < current_price
        ]

        # Cluster nearby levels and score strength
        resistances = self._cluster_levels(
            [l for l in all_resistance_candidates if l > current_price],
            data, level_type="resistance"
        )
        supports = self._cluster_levels(
            [l for l in all_support_candidates if l < current_price],
            data, level_type="support"
        )

        # Filter to significant levels
        resistances = [r for r in resistances if r["strength"] >= self.min_touches]
        supports = [s for s in supports if s["strength"] >= self.min_touches]

        # Sort: supports descending (nearest first), resistances ascending
        supports.sort(key=lambda x: x["level"], reverse=True)
        resistances.sort(key=lambda x: x["level"])

        nearest_support = supports[0]["level"] if supports else current_price * 0.95
        nearest_resistance = resistances[0]["level"] if resistances else current_price * 1.05

        return {
            "supports": supports[:5],       # top 5 support levels
            "resistances": resistances[:5],  # top 5 resistance levels
            "nearest_support": round(nearest_support, 2),
            "nearest_resistance": round(nearest_resistance, 2),
            "current_price": round(current_price, 2),
            "support_distance_pct": round(
                (current_price - nearest_support) / current_price * 100, 2
            ),
            "resistance_distance_pct": round(
                (nearest_resistance - current_price) / current_price * 100, 2
            ),
        }

    def is_near_level(self, price: float, level: float) -> bool:
        """Returns True if price is within zone_pct of a level."""
        return abs(price - level) / level <= self.zone_pct

    def classify_position(self, price: float, sr_data: dict) -> str:
        """
        Classify price position relative to S/R structure.
        
        Returns one of:
            'at_support', 'at_resistance', 'in_range', 
            'above_resistance', 'below_support'
        """
        ns = sr_data.get("nearest_support", 0)
        nr = sr_data.get("nearest_resistance", float("inf"))

        if self.is_near_level(price, ns):
            return "at_support"
        if self.is_near_level(price, nr):
            return "at_resistance"
        if price > nr:
            return "above_resistance"
        if price < ns:
            return "below_support"
        return "in_range"

    # ── Internal Methods ──────────────────────────────────────────

    def _find_swing_highs(self, df: pd.DataFrame, window: int = 5) -> list[float]:
        """
        Find swing highs: candle is higher than `window` candles on each side.
        """
        highs = df["High"].values
        swing_highs = []

        for i in range(window, len(highs) - window):
            is_swing = all(highs[i] > highs[i - j] for j in range(1, window + 1)) and \
                       all(highs[i] > highs[i + j] for j in range(1, window + 1))
            if is_swing:
                swing_highs.append(float(highs[i]))

        return swing_highs

    def _find_swing_lows(self, df: pd.DataFrame, window: int = 5) -> list[float]:
        """Find swing lows: candle is lower than `window` candles on each side."""
        lows = df["Low"].values
        swing_lows = []

        for i in range(window, len(lows) - window):
            is_swing = all(lows[i] < lows[i - j] for j in range(1, window + 1)) and \
                       all(lows[i] < lows[i + j] for j in range(1, window + 1))
            if is_swing:
                swing_lows.append(float(lows[i]))

        return swing_lows

    def _cluster_levels(
        self, levels: list[float], df: pd.DataFrame, level_type: str
    ) -> list[dict]:
        """
        Merge nearby price levels (within zone_pct of each other).
        Score each cluster by how many times price touched it.
        """
        if not levels:
            return []

        levels_sorted = sorted(set(levels))
        clusters = []
        used = set()

        for i, base in enumerate(levels_sorted):
            if i in used:
                continue

            cluster = [base]
            for j, other in enumerate(levels_sorted):
                if j != i and j not in used:
                    if abs(other - base) / base <= self.zone_pct * 2:
                        cluster.append(other)
                        used.add(j)
            used.add(i)

            avg_level = float(np.mean(cluster))
            strength = self._count_touches(df, avg_level)

            clusters.append({
                "level": round(avg_level, 2),
                "strength": strength,
                "type": level_type,
            })

        return clusters

    def _count_touches(self, df: pd.DataFrame, level: float) -> int:
        """
        Count how many candles 'touched' a level (High or Low within zone).
        More touches = stronger S/R level.
        """
        zone_high = level * (1 + self.zone_pct)
        zone_low = level * (1 - self.zone_pct)

        touches = 0
        for _, row in df.iterrows():
            if (zone_low <= row["High"] <= zone_high) or \
               (zone_low <= row["Low"] <= zone_high):
                touches += 1

        return touches

    @staticmethod
    def _get_round_numbers(price: float, pct_range: float = 0.15) -> list[float]:
        """
        Generate round numbers near current price.
        E.g., for price=225, returns [200, 220, 225, 230, 250] etc.
        """
        rounds = []
        low = price * (1 - pct_range)
        high = price * (1 + pct_range)

        # Round to nearest 5, 10, 50, 100
        for step in [5, 10, 25, 50, 100]:
            start = round(low / step) * step
            end = round(high / step) * step
            val = start
            while val <= end:
                if low <= val <= high:
                    rounds.append(float(val))
                val += step

        return list(set(rounds))
