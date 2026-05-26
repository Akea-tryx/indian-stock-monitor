"""
analysis/indicators.py
Calculates all technical indicators using pandas-ta.
Pure functions — no side effects, fully testable.
"""
import numpy as np
import pandas as pd
import pandas_ta as ta

from config.settings import config
from utils.logger import get_logger

logger = get_logger("analysis.indicators")


class IndicatorEngine:
    """
    Adds technical indicators to an OHLCV DataFrame.
    All methods return a new DataFrame (non-destructive).
    """

    @staticmethod
    def add_all(df: pd.DataFrame) -> pd.DataFrame:
        """
        Adds the full indicator suite to the DataFrame.
        Returns enriched DataFrame with all indicator columns.
        """
        df = df.copy()
        df = IndicatorEngine.add_moving_averages(df)
        df = IndicatorEngine.add_rsi(df)
        df = IndicatorEngine.add_macd(df)
        df = IndicatorEngine.add_bollinger_bands(df)
        df = IndicatorEngine.add_volume_indicators(df)
        df = IndicatorEngine.add_atr(df)
        df = IndicatorEngine.add_stochastic(df)
        df = IndicatorEngine.add_adx(df)
        return df

    @staticmethod
    def add_moving_averages(df: pd.DataFrame) -> pd.DataFrame:
        """EMA 20, 50, 200 + SMA 20, 50."""
        df = df.copy()
        df[f"EMA_{config.EMA_SHORT}"] = ta.ema(df["Close"], length=config.EMA_SHORT)
        df[f"EMA_{config.EMA_MEDIUM}"] = ta.ema(df["Close"], length=config.EMA_MEDIUM)
        df[f"EMA_{config.EMA_LONG}"] = ta.ema(df["Close"], length=config.EMA_LONG)
        df["SMA_20"] = ta.sma(df["Close"], length=20)
        df["SMA_50"] = ta.sma(df["Close"], length=50)
        return df

    @staticmethod
    def add_rsi(df: pd.DataFrame) -> pd.DataFrame:
        """RSI with configurable period."""
        df = df.copy()
        df["RSI"] = ta.rsi(df["Close"], length=config.RSI_PERIOD)
        return df

    @staticmethod
    def add_macd(df: pd.DataFrame) -> pd.DataFrame:
        """MACD with signal line and histogram."""
        df = df.copy()
        macd = ta.macd(
            df["Close"],
            fast=config.MACD_FAST,
            slow=config.MACD_SLOW,
            signal=config.MACD_SIGNAL,
        )
        if macd is not None and not macd.empty:
            df["MACD"] = macd[f"MACD_{config.MACD_FAST}_{config.MACD_SLOW}_{config.MACD_SIGNAL}"]
            df["MACD_Signal"] = macd[f"MACDs_{config.MACD_FAST}_{config.MACD_SLOW}_{config.MACD_SIGNAL}"]
            df["MACD_Hist"] = macd[f"MACDh_{config.MACD_FAST}_{config.MACD_SLOW}_{config.MACD_SIGNAL}"]
        return df

    @staticmethod
    def add_bollinger_bands(df: pd.DataFrame) -> pd.DataFrame:
        """Bollinger Bands: upper, middle (SMA), lower + %B."""
        df = df.copy()
        bb = ta.bbands(df["Close"], length=config.BB_PERIOD, std=config.BB_STD)
        if bb is not None and not bb.empty:
            # pandas-ta appends std twice in some versions: BBU_20_2.0_2.0
            std_str = str(config.BB_STD)
            bbu_col = next((c for c in bb.columns if c.startswith("BBU_")), None)
            bbm_col = next((c for c in bb.columns if c.startswith("BBM_")), None)
            bbl_col = next((c for c in bb.columns if c.startswith("BBL_")), None)
            if bbu_col:
                df["BB_Upper"] = bb[bbu_col]
                df["BB_Mid"]   = bb[bbm_col]
                df["BB_Lower"] = bb[bbl_col]
            df["BB_Width"] = (df["BB_Upper"] - df["BB_Lower"]) / df["BB_Mid"]
            # %B: where price sits within the band (0=lower, 1=upper)
            df["BB_PctB"] = (df["Close"] - df["BB_Lower"]) / (
                df["BB_Upper"] - df["BB_Lower"]
            )
        return df

    @staticmethod
    def add_volume_indicators(df: pd.DataFrame) -> pd.DataFrame:
        """Volume MA, Volume Ratio, OBV."""
        df = df.copy()
        df["Volume_MA"] = ta.sma(df["Volume"].astype(float), length=config.VOLUME_MA_PERIOD)
        df["Volume_Ratio"] = df["Volume"] / df["Volume_MA"]
        df["OBV"] = ta.obv(df["Close"], df["Volume"])
        return df

    @staticmethod
    def add_atr(df: pd.DataFrame) -> pd.DataFrame:
        """Average True Range for volatility & stop-loss sizing."""
        df = df.copy()
        df["ATR"] = ta.atr(df["High"].astype(float), df["Low"].astype(float), df["Close"].astype(float), length=config.ATR_PERIOD)
        # ATR as % of price for normalization
        df["ATR_Pct"] = df["ATR"] / df["Close"] * 100
        return df

    @staticmethod
    def add_stochastic(df: pd.DataFrame) -> pd.DataFrame:
        """Stochastic Oscillator %K and %D."""
        df = df.copy()
        stoch = ta.stoch(df["High"], df["Low"], df["Close"])
        if stoch is not None and not stoch.empty:
            df["Stoch_K"] = stoch["STOCHk_14_3_3"]
            df["Stoch_D"] = stoch["STOCHd_14_3_3"]
        return df

    @staticmethod
    def add_adx(df: pd.DataFrame) -> pd.DataFrame:
        """
        ADX (Average Directional Index): trend strength.
        ADX > 25 = trending, < 20 = ranging
        """
        df = df.copy()
        adx = ta.adx(df["High"], df["Low"], df["Close"])
        if adx is not None and not adx.empty:
            df["ADX"] = adx["ADX_14"]
            df["DI_Plus"] = adx["DMP_14"]
            df["DI_Minus"] = adx["DMN_14"]
        return df

    @staticmethod
    def get_latest_values(df: pd.DataFrame) -> dict:
        """
        Extract the most recent indicator values as a clean dict.
        Used for signal generation and AI context.
        """
        if df.empty:
            return {}

        latest = df.iloc[-1]
        prev = df.iloc[-2] if len(df) > 1 else latest

        def _f(val, default=0.0):
            """Safe float conversion — handles NaN and None."""
            try:
                v = float(val)
                import math
                return default if math.isnan(v) else v
            except (TypeError, ValueError):
                return default

        return {
            "close": round(_f(latest["Close"]), 2),
            "open": round(_f(latest["Open"]), 2),
            "high": round(_f(latest["High"]), 2),
            "low": round(_f(latest["Low"]), 2),
            "volume": int(_f(latest["Volume"])),
            "rsi": round(_f(latest.get("RSI"), 50), 2),
            "ema_20": round(_f(latest.get(f"EMA_{config.EMA_SHORT}")), 2),
            "ema_50": round(_f(latest.get(f"EMA_{config.EMA_MEDIUM}")), 2),
            "ema_200": round(_f(latest.get(f"EMA_{config.EMA_LONG}")), 2),
            "macd": round(_f(latest.get("MACD")), 4),
            "macd_signal": round(_f(latest.get("MACD_Signal")), 4),
            "macd_hist": round(_f(latest.get("MACD_Hist")), 4),
            "macd_hist_prev": round(_f(prev.get("MACD_Hist")), 4),
            "bb_upper": round(_f(latest.get("BB_Upper")), 2),
            "bb_lower": round(_f(latest.get("BB_Lower")), 2),
            "bb_pctb": round(_f(latest.get("BB_PctB"), 0.5), 3),
            "bb_width": round(_f(latest.get("BB_Width")), 4),
            "volume_ratio": round(_f(latest.get("Volume_Ratio"), 1.0), 2),
            "atr": round(_f(latest.get("ATR")), 2),
            "atr_pct": round(_f(latest.get("ATR_Pct")), 2),
            "adx": round(_f(latest.get("ADX")), 2),
            "di_plus": round(_f(latest.get("DI_Plus")), 2),
            "di_minus": round(_f(latest.get("DI_Minus")), 2),
            "stoch_k": round(_f(latest.get("Stoch_K"), 50), 2),
            "stoch_d": round(_f(latest.get("Stoch_D"), 50), 2),
        }

    @staticmethod
    def detect_candlestick_patterns(df: pd.DataFrame) -> dict:
        """
        Detect key candlestick patterns on the last 3 candles.
        Returns dict of pattern_name -> bool.
        """
        if len(df) < 3:
            return {}

        latest = df.iloc[-1]
        prev = df.iloc[-2]

        o, h, l, c = float(latest["Open"]), float(latest["High"]), float(latest["Low"]), float(latest["Close"])
        po, ph, pl, pc = float(prev["Open"]), float(prev["High"]), float(prev["Low"]), float(prev["Close"])

        body = abs(c - o)
        upper_shadow = h - max(o, c)
        lower_shadow = min(o, c) - l
        total_range = h - l if h != l else 0.0001

        patterns = {}

        # Doji (body < 10% of range)
        patterns["doji"] = body < (0.1 * total_range)

        # Hammer (lower shadow > 2x body, small upper shadow, in downtrend)
        patterns["hammer"] = (
            lower_shadow > 2 * body
            and upper_shadow < body
            and c > o
        )

        # Shooting Star (upper shadow > 2x body, small lower shadow, in uptrend)
        patterns["shooting_star"] = (
            upper_shadow > 2 * body
            and lower_shadow < body
            and c < o
        )

        # Bullish Engulfing
        patterns["bullish_engulfing"] = (
            pc < po  # prev was red
            and c > o  # current is green
            and o < pc  # current open below prev close
            and c > po  # current close above prev open
        )

        # Bearish Engulfing
        patterns["bearish_engulfing"] = (
            pc > po  # prev was green
            and c < o  # current is red
            and o > pc  # current open above prev close
            and c < po  # current close below prev open
        )

        return {k: bool(v) for k, v in patterns.items()}
