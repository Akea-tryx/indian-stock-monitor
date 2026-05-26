"""
api/app.py
Flask REST API — Backend for the web dashboard.

Endpoints:
  GET  /api/health                  — health check
  GET  /api/watchlist               — list monitored tickers
  GET  /api/analyze/<ticker>        — full V2 analysis
  GET  /api/quote/<ticker>          — live price quote
  GET  /api/chart/<ticker>          — OHLCV + indicator data for charts
  GET  /api/portfolio               — portfolio summary
  POST /api/portfolio/add           — add position
  POST /api/portfolio/close         — close position
  GET  /api/backtest/<ticker>       — run backtest (cached)
  GET  /api/signals                 — latest signals for all watched stocks

Run: python api/app.py
"""
import os
import sys
import json
from datetime import datetime, timedelta
from functools import wraps

from flask import Flask, jsonify, request
from flask_cors import CORS

# Add parent to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config.settings import config
from data.fetcher import DataFetcher
from analysis.indicators import IndicatorEngine
from analysis.signals import SignalGenerator
from strategies.support_resistance import SupportResistance
from strategies.breakout import BreakoutDetector, TrendAnalyzer
from risk.manager import RiskManager
from ai.reasoning import AIReasoner
from ai.regime import RegimeDetector
from portfolio.tracker import PortfolioTracker, Position
from utils.logger import get_logger

logger = get_logger("api.app")

app = Flask(__name__)
CORS(app)

# ── Singletons ─────────────────────────────────────────────────────
fetcher = DataFetcher()
indicator_engine = IndicatorEngine()
signal_gen = SignalGenerator()
sr_detector = SupportResistance()
breakout_detector = BreakoutDetector()
trend_analyzer = TrendAnalyzer()
risk_manager = RiskManager()
ai_reasoner = AIReasoner()
regime_detector = RegimeDetector()
portfolio = PortfolioTracker()

# ── Signal cache (avoid hammering yfinance) ────────────────────────
_signal_cache: dict = {}
_CACHE_TTL = 300  # 5 minutes


def cached_response(ttl: int = _CACHE_TTL):
    """Simple time-based cache decorator for API endpoints."""
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            key = f"{func.__name__}_{args}_{kwargs}"
            cached = _signal_cache.get(key)
            if cached:
                data, ts = cached
                if (datetime.now() - ts).total_seconds() < ttl:
                    return jsonify({**data, "_cached": True})
            result = func(*args, **kwargs)
            if hasattr(result, "json"):
                _signal_cache[key] = (result.json, datetime.now())
            return result
        return wrapper
    return decorator


# ── Helper ─────────────────────────────────────────────────────────

def analyze_ticker(ticker: str) -> dict:
    """Core analysis pipeline — called by multiple endpoints."""
    df = fetcher.get_daily(ticker, days=180)
    if df is None or len(df) < 60:
        return {"error": f"Insufficient data for {ticker}"}

    df_ind = IndicatorEngine.add_all(df)
    ind = IndicatorEngine.get_latest_values(df_ind)
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S IST")

    signal = signal_gen.generate(ticker, ind, timestamp)
    sr_data = sr_detector.detect(df_ind)
    breakout = breakout_detector.detect(df_ind, sr_data, ind)
    trend = trend_analyzer.analyze(df_ind, ind)
    regime = regime_detector.detect(df_ind, ind)

    trade_setup = None
    if signal.signal == "BUY":
        ts = risk_manager.calculate_long_setup(
            ticker=ticker, entry=ind["close"], atr=ind["atr"],
            nearest_support=sr_data.get("nearest_support"),
            nearest_resistance=sr_data.get("nearest_resistance"),
        )
        if risk_manager.validate_rr(ts):
            trade_setup = ts.to_dict()
    elif signal.signal == "SELL":
        ts = risk_manager.calculate_short_setup(
            ticker=ticker, entry=ind["close"], atr=ind["atr"],
            nearest_support=sr_data.get("nearest_support"),
            nearest_resistance=sr_data.get("nearest_resistance"),
        )
        if risk_manager.validate_rr(ts):
            trade_setup = ts.to_dict()

    ai_result = ai_reasoner.analyze(
        ticker=ticker, signal_type=signal.signal,
        confidence=signal.confidence, indicators=ind,
        sr_data=sr_data, trend_data=trend,
        trade_setup=trade_setup,
    )

    final_conf = min(1.0, signal.confidence + ai_result.get("confidence_adjustment", 0))

    return {
        "ticker": ticker,
        "name": config.STOCK_NAMES.get(ticker, ticker),
        "timestamp": timestamp,
        "signal": signal.signal,
        "confidence": round(final_conf, 3),
        "price": ind["close"],
        "change_pct": round(
            (ind["close"] - ind.get("prev_close", ind["close"])) / ind.get("prev_close", ind["close"]) * 100
            if ind.get("prev_close") else 0, 2
        ),
        "indicators": {k: v for k, v in ind.items() if k not in ("volume",)},
        "sr_data": {
            "nearest_support": sr_data.get("nearest_support"),
            "nearest_resistance": sr_data.get("nearest_resistance"),
            "support_distance_pct": sr_data.get("support_distance_pct"),
            "resistance_distance_pct": sr_data.get("resistance_distance_pct"),
            "supports": sr_data.get("supports", []),
            "resistances": sr_data.get("resistances", []),
        },
        "breakout": {
            "type": breakout.get("breakout_type"),
            "confirmed": breakout.get("confirmed"),
            "quality_score": breakout.get("quality_score"),
        },
        "trend": trend,
        "regime": regime.to_dict(),
        "trade_setup": trade_setup,
        "ai": {
            "reasoning": ai_result.get("reasoning", ""),
            "risks": ai_result.get("key_risks", []),
            "recommendation": ai_result.get("recommendation", ""),
        },
        "signal_reasons": signal.reasons,
    }


# ── Routes ─────────────────────────────────────────────────────────

@app.route("/api/health")
def health():
    return jsonify({
        "status": "ok",
        "timestamp": datetime.now().isoformat(),
        "watchlist": config.WATCH_LIST,
        "version": "3.0",
    })


@app.route("/api/watchlist")
def watchlist():
    return jsonify({
        "tickers": [
            {"ticker": t, "name": config.STOCK_NAMES.get(t, t)}
            for t in config.WATCH_LIST
        ]
    })


@app.route("/api/quote/<ticker>")
def get_quote(ticker: str):
    try:
        ticker = ticker.upper()
        if "." not in ticker:
            ticker += ".NS"
        quote = fetcher.get_quote(ticker)
        return jsonify(quote)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/analyze/<ticker>")
def analyze(ticker: str):
    try:
        ticker = ticker.upper()
        if "." not in ticker:
            ticker += ".NS"

        # Check cache
        cache_key = f"analyze_{ticker}"
        cached = _signal_cache.get(cache_key)
        if cached:
            data, ts = cached
            if (datetime.now() - ts).total_seconds() < _CACHE_TTL:
                return jsonify({**data, "_cached": True})

        result = analyze_ticker(ticker)
        _signal_cache[cache_key] = (result, datetime.now())
        return jsonify(result)

    except Exception as e:
        logger.error(f"Analyze error for {ticker}: {e}", exc_info=True)
        return jsonify({"error": str(e)}), 500


@app.route("/api/signals")
def all_signals():
    """Get latest signals for all watched stocks."""
    results = []
    for ticker in config.WATCH_LIST:
        try:
            result = analyze_ticker(ticker)
            results.append(result)
        except Exception as e:
            results.append({"ticker": ticker, "error": str(e)})
    return jsonify({"signals": results, "timestamp": datetime.now().isoformat()})


@app.route("/api/chart/<ticker>")
def get_chart_data(ticker: str):
    """
    OHLCV + indicator data formatted for Chart.js / Lightweight Charts.
    Query params: days=90, interval=1d
    """
    try:
        ticker = ticker.upper()
        if "." not in ticker:
            ticker += ".NS"

        days = int(request.args.get("days", 90))
        interval = request.args.get("interval", "1d")

        df = fetcher.get_daily(ticker, days=days)
        if df is None:
            return jsonify({"error": "No data"}), 404

        df = IndicatorEngine.add_all(df)
        df = df.reset_index()

        # Format for frontend
        candles = []
        for _, row in df.iterrows():
            date_val = row.get("Date", row.get("Datetime", ""))
            candles.append({
                "time": str(date_val)[:10],
                "open": round(float(row["Open"]), 2),
                "high": round(float(row["High"]), 2),
                "low": round(float(row["Low"]), 2),
                "close": round(float(row["Close"]), 2),
                "volume": int(row["Volume"]),
                "ema20": round(float(row.get(f"EMA_{config.EMA_SHORT}", 0) or 0), 2),
                "ema50": round(float(row.get(f"EMA_{config.EMA_MEDIUM}", 0) or 0), 2),
                "ema200": round(float(row.get(f"EMA_{config.EMA_LONG}", 0) or 0), 2),
                "rsi": round(float(row.get("RSI", 50) or 50), 2),
                "macd": round(float(row.get("MACD", 0) or 0), 4),
                "macd_signal": round(float(row.get("MACD_Signal", 0) or 0), 4),
                "bb_upper": round(float(row.get("BB_Upper", 0) or 0), 2),
                "bb_lower": round(float(row.get("BB_Lower", 0) or 0), 2),
                "volume_ma": round(float(row.get("Volume_MA", 0) or 0), 0),
            })

        # Filter out nulls / warmup zeros
        candles = [c for c in candles if c["ema20"] > 0]

        return jsonify({
            "ticker": ticker,
            "name": config.STOCK_NAMES.get(ticker, ticker),
            "candles": candles,
            "count": len(candles),
        })

    except Exception as e:
        logger.error(f"Chart data error: {e}", exc_info=True)
        return jsonify({"error": str(e)}), 500


@app.route("/api/portfolio", methods=["GET"])
def get_portfolio():
    quotes = fetcher.get_multiple_quotes(config.WATCH_LIST)
    prices = {t: q.get("price", 0) for t, q in quotes.items() if "error" not in q}
    portfolio.update_prices(prices)
    return jsonify(portfolio.get_summary())


@app.route("/api/portfolio/add", methods=["POST"])
def add_position():
    data = request.json
    try:
        pos = Position(
            ticker=data["ticker"],
            name=config.STOCK_NAMES.get(data["ticker"], data["ticker"]),
            direction=data["direction"],
            entry_price=float(data["entry_price"]),
            quantity=int(data["quantity"]),
            stop_loss=float(data["stop_loss"]),
            target_1=float(data["target_1"]),
            target_2=float(data["target_2"]),
            entry_date=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            strategy=data.get("strategy", "Manual"),
            current_price=float(data["entry_price"]),
        )
        success = portfolio.add_position(pos)
        return jsonify({"success": success})
    except Exception as e:
        return jsonify({"error": str(e)}), 400


@app.route("/api/portfolio/close", methods=["POST"])
def close_position():
    data = request.json
    try:
        trade = portfolio.close_position(
            ticker=data["ticker"],
            exit_price=float(data["exit_price"]),
            exit_reason=data.get("exit_reason", "manual"),
        )
        if trade:
            return jsonify({"success": True, "trade": trade.to_dict()})
        return jsonify({"success": False, "error": "Position not found"})
    except Exception as e:
        return jsonify({"error": str(e)}), 400


@app.route("/api/backtest/<ticker>")
def run_backtest_api(ticker: str):
    """Run backtest for a ticker. May take 30-60s."""
    try:
        ticker = ticker.upper()
        if "." not in ticker:
            ticker += ".NS"

        days = int(request.args.get("days", 365))
        df = fetcher.get_daily(ticker, days=days, use_cache=False)
        if df is None:
            return jsonify({"error": "No data"}), 404

        df = IndicatorEngine.add_all(df)
        from backtesting.engine import BacktestEngine
        engine = BacktestEngine()
        result = engine.run(df, ticker)
        return jsonify(result.to_dict())
    except Exception as e:
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    logger.info(f"Starting API server on {config.FLASK_HOST}:{config.FLASK_PORT}")
    app.run(
        host=config.FLASK_HOST,
        port=config.FLASK_PORT,
        debug=config.FLASK_DEBUG,
    )
