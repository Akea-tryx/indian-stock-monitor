"""
data/fetcher.py
Fetches OHLCV data from Yahoo Finance for NSE-listed stocks.
Primary source: yfinance (free, no API key needed)
Fallback: Alpha Vantage (requires key, for fundamentals)
"""
import time
from datetime import datetime, timedelta
from typing import Optional

import pandas as pd
import yfinance as yf

from config.settings import config
from utils.logger import get_logger

logger = get_logger("data.fetcher")


class DataFetcher:
    """
    Fetches historical and intraday OHLCV data for Indian equities.
    
    NSE tickers follow the format: SYMBOL.NS (e.g., NMDC.NS)
    BSE tickers: SYMBOL.BO
    """

    # yfinance rate-limit: ~2000 req/hour. We throttle below this.
    _REQUEST_DELAY = 0.5  # seconds between requests

    def __init__(self):
        self._cache: dict[str, tuple[pd.DataFrame, datetime]] = {}
        self._cache_ttl_seconds = 60 * 5  # 5-minute cache

    # ── Public API ────────────────────────────────────────────────

    def get_daily(
        self,
        ticker: str,
        days: int = config.HISTORY_DAYS,
        use_cache: bool = True,
    ) -> pd.DataFrame:
        """
        Fetch daily OHLCV bars.

        Args:
            ticker: NSE ticker e.g. 'NMDC.NS'
            days: Number of calendar days of history
            use_cache: Return cached data if fresh

        Returns:
            DataFrame with columns: Open High Low Close Volume
            Index: DatetimeIndex (UTC, normalized to IST dates)
        """
        cache_key = f"daily_{ticker}_{days}"
        cached = self._get_cached(cache_key)
        if use_cache and cached is not None:
            logger.debug(f"Cache hit: {cache_key}")
            return cached

        end = datetime.now()
        start = end - timedelta(days=days)

        df = self._fetch_yfinance(ticker, start, end, interval="1d")
        if df is not None and not df.empty:
            self._set_cache(cache_key, df)
        return df

    def get_intraday(
        self,
        ticker: str,
        interval: str = config.INTRADAY_INTERVAL,
        days: int = 5,
        use_cache: bool = True,
    ) -> pd.DataFrame:
        """
        Fetch intraday OHLCV bars.
        yfinance limit: 15m data available for last 60 days, 
                        1m data for last 7 days.

        Args:
            ticker: NSE ticker
            interval: '1m', '5m', '15m', '30m', '1h'
            days: Number of days back (max 60 for 15m)

        Returns:
            DataFrame with OHLCV, DatetimeIndex in IST
        """
        cache_key = f"intra_{ticker}_{interval}_{days}"
        cached = self._get_cached(cache_key, ttl=60)  # 1-min cache for intraday
        if use_cache and cached is not None:
            return cached

        end = datetime.now()
        start = end - timedelta(days=days)

        df = self._fetch_yfinance(ticker, start, end, interval=interval)
        if df is not None and not df.empty:
            self._set_cache(cache_key, df)
        return df

    def get_quote(self, ticker: str) -> dict:
        """
        Get latest price quote + basic info.

        Returns:
            dict with keys: price, prev_close, change_pct, volume,
                            market_cap, pe_ratio, week_52_high, week_52_low
        """
        try:
            t = yf.Ticker(ticker)
            info = t.info
            hist = t.history(period="2d")

            if hist.empty:
                raise ValueError(f"No data returned for {ticker}")

            price = float(hist["Close"].iloc[-1])
            prev_close = float(hist["Close"].iloc[-2]) if len(hist) > 1 else price
            change_pct = ((price - prev_close) / prev_close) * 100

            return {
                "ticker": ticker,
                "name": info.get("longName", ticker),
                "price": round(price, 2),
                "prev_close": round(prev_close, 2),
                "change": round(price - prev_close, 2),
                "change_pct": round(change_pct, 2),
                "volume": int(hist["Volume"].iloc[-1]),
                "avg_volume": info.get("averageVolume", 0),
                "market_cap": info.get("marketCap", 0),
                "pe_ratio": info.get("trailingPE", None),
                "week_52_high": info.get("fiftyTwoWeekHigh", None),
                "week_52_low": info.get("fiftyTwoWeekLow", None),
                "sector": info.get("sector", "Unknown"),
                "timestamp": datetime.now().isoformat(),
            }

        except Exception as e:
            logger.error(f"Quote fetch failed for {ticker}: {e}")
            return {"ticker": ticker, "error": str(e)}

    def get_multiple_quotes(self, tickers: list[str]) -> dict[str, dict]:
        """Batch fetch quotes for multiple tickers."""
        results = {}
        for ticker in tickers:
            results[ticker] = self.get_quote(ticker)
            time.sleep(self._REQUEST_DELAY)
        return results

    # ── Internal Helpers ──────────────────────────────────────────

    def _fetch_yfinance(
        self,
        ticker: str,
        start: datetime,
        end: datetime,
        interval: str,
    ) -> Optional[pd.DataFrame]:
        """Core yfinance fetch with error handling and column normalization."""
        try:
            logger.info(f"Fetching {ticker} | interval={interval} | {start.date()} → {end.date()}")
            time.sleep(self._REQUEST_DELAY)

            df = yf.download(
                ticker,
                start=start.strftime("%Y-%m-%d"),
                end=end.strftime("%Y-%m-%d"),
                interval=interval,
                progress=False,
                auto_adjust=True,  # adjust for splits/dividends
                actions=False,
            )

            if df.empty:
                logger.warning(f"Empty data returned for {ticker}")
                return None

            # Normalize column names
            df.columns = [c[0] if isinstance(c, tuple) else c for c in df.columns]
            df.columns = [c.capitalize() for c in df.columns]

            # Ensure standard columns exist
            required = ["Open", "High", "Low", "Close", "Volume"]
            missing = [c for c in required if c not in df.columns]
            if missing:
                logger.error(f"Missing columns {missing} for {ticker}")
                return None

            # Drop rows with NaN in Close
            df = df.dropna(subset=["Close"])

            # Add ticker column for multi-stock DataFrames
            df["Ticker"] = ticker

            logger.info(f"Fetched {len(df)} bars for {ticker}")
            return df

        except Exception as e:
            logger.error(f"yfinance fetch error for {ticker}: {e}", exc_info=True)
            return None

    def _get_cached(self, key: str, ttl: int = None) -> Optional[pd.DataFrame]:
        """Return cached DataFrame if not expired."""
        if key not in self._cache:
            return None
        df, ts = self._cache[key]
        age = (datetime.now() - ts).total_seconds()
        limit = ttl if ttl is not None else self._cache_ttl_seconds
        if age > limit:
            del self._cache[key]
            return None
        return df.copy()

    def _set_cache(self, key: str, df: pd.DataFrame):
        """Store DataFrame in cache with timestamp."""
        self._cache[key] = (df.copy(), datetime.now())


# ── Module-level singleton ─────────────────────────────────────────
fetcher = DataFetcher()
