"""
tests/test_data.py
Quick integration test — validates the full pipeline end-to-end.
Run: python tests/test_data.py

Does NOT require Telegram or API keys.
Uses real yfinance data (requires internet).
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd

PASS = "✓"
FAIL = "✗"
results = []

def test(name: str, fn):
    """Run a single test, catch exceptions, record result."""
    try:
        result = fn()
        if result is False:
            results.append((FAIL, name, "Returned False"))
            print(f"  {FAIL} {name}")
        else:
            results.append((PASS, name, ""))
            print(f"  {PASS} {name}")
        return result
    except Exception as e:
        results.append((FAIL, name, str(e)))
        print(f"  {FAIL} {name}: {e}")
        return None


print("\n" + "═"*55)
print("  Indian Stock Monitor — Integration Tests")
print("═"*55)

# ── Test 1: Config ────────────────────────────────────────────
print("\n[1] CONFIG")
def t_config():
    from config.settings import config
    assert config.WATCH_LIST, "Watch list is empty"
    assert "NMDC.NS" in config.WATCH_LIST, "NMDC.NS not in watch list"
    assert "TATASTEEL.NS" in config.WATCH_LIST, "TATASTEEL.NS not in watch list"
    assert config.RSI_PERIOD == 14
    return True
test("Config loads correctly", t_config)

# ── Test 2: Data Fetch ────────────────────────────────────────
print("\n[2] DATA FETCHING")
df_nmdc = None
df_tata = None

def t_fetch_nmdc():
    global df_nmdc
    from data.fetcher import DataFetcher
    f = DataFetcher()
    df_nmdc = f.get_daily("NMDC.NS", days=90)
    assert df_nmdc is not None, "DataFrame is None"
    assert len(df_nmdc) > 30, f"Too few rows: {len(df_nmdc)}"
    assert "Close" in df_nmdc.columns
    assert "Volume" in df_nmdc.columns
    print(f"     → {len(df_nmdc)} daily bars fetched")
    return True
test("Fetch NMDC.NS daily data", t_fetch_nmdc)

def t_fetch_tata():
    global df_tata
    from data.fetcher import DataFetcher
    f = DataFetcher()
    df_tata = f.get_daily("TATASTEEL.NS", days=90)
    assert df_tata is not None
    assert len(df_tata) > 30
    print(f"     → {len(df_tata)} daily bars fetched")
    return True
test("Fetch TATASTEEL.NS daily data", t_fetch_tata)

def t_quote():
    from data.fetcher import DataFetcher
    f = DataFetcher()
    q = f.get_quote("NMDC.NS")
    assert "price" in q, f"No price in quote: {q}"
    assert q["price"] > 0
    print(f"     → NMDC price: ₹{q['price']}")
    return True
test("Get live quote for NMDC.NS", t_quote)

# ── Test 3: Indicators ────────────────────────────────────────
print("\n[3] INDICATORS")
df_ind = None

def t_indicators():
    global df_ind
    if df_nmdc is None:
        return False
    from analysis.indicators import IndicatorEngine
    df_ind = IndicatorEngine.add_all(df_nmdc)
    required = ["RSI", "MACD", "BB_Upper", "BB_Lower", "Volume_MA",
                "ATR", "ADX", "EMA_20", "EMA_50", "EMA_200"]
    missing = [c for c in required if c not in df_ind.columns]
    assert not missing, f"Missing columns: {missing}"
    print(f"     → {len(df_ind.columns)} columns computed")
    return True
test("Calculate all indicators", t_indicators)

def t_latest_values():
    if df_ind is None:
        return False
    from analysis.indicators import IndicatorEngine
    vals = IndicatorEngine.get_latest_values(df_ind)
    required_keys = ["close", "rsi", "ema_20", "ema_50", "ema_200",
                     "macd", "volume_ratio", "atr", "adx"]
    missing = [k for k in required_keys if k not in vals]
    assert not missing, f"Missing keys: {missing}"
    assert vals["close"] > 0
    print(f"     → close=₹{vals['close']}, rsi={vals['rsi']:.1f}, adx={vals['adx']:.1f}")
    return True
test("Extract latest indicator values", t_latest_values)

def t_candlestick():
    if df_ind is None:
        return False
    from analysis.indicators import IndicatorEngine
    patterns = IndicatorEngine.detect_candlestick_patterns(df_ind)
    assert isinstance(patterns, dict)
    assert "doji" in patterns
    active = [k for k, v in patterns.items() if v]
    print(f"     → Patterns detected: {active if active else 'none'}")
    return True
test("Candlestick pattern detection", t_candlestick)

# ── Test 4: Signals ───────────────────────────────────────────
print("\n[4] SIGNAL GENERATION")

def t_signal():
    if df_ind is None:
        return False
    from analysis.indicators import IndicatorEngine
    from analysis.signals import SignalGenerator
    vals = IndicatorEngine.get_latest_values(df_ind)
    gen = SignalGenerator()
    sig = gen.generate("NMDC.NS", vals, "2024-01-01 10:00:00")
    assert sig.signal in ("BUY", "SELL", "HOLD")
    assert 0 <= sig.confidence <= 1
    assert len(sig.reasons) > 0
    print(f"     → Signal: {sig.signal} | Confidence: {sig.confidence:.3f}")
    print(f"     → Reasons: {len(sig.reasons)} generated")
    return True
test("Generate signal for NMDC.NS", t_signal)

# ── Test 5: Support & Resistance ─────────────────────────────
print("\n[5] STRATEGY ENGINE")

def t_sr():
    if df_ind is None:
        return False
    from strategies.support_resistance import SupportResistance
    sr = SupportResistance()
    result = sr.detect(df_ind)
    assert "nearest_support" in result
    assert "nearest_resistance" in result
    assert result["nearest_support"] < result["current_price"]
    assert result["nearest_resistance"] > result["current_price"]
    print(f"     → Support: ₹{result['nearest_support']:,.2f} | "
          f"Resistance: ₹{result['nearest_resistance']:,.2f}")
    print(f"     → Levels: {len(result['supports'])} supports, "
          f"{len(result['resistances'])} resistances")
    return True
test("Detect Support & Resistance levels", t_sr)

def t_breakout():
    if df_ind is None:
        return False
    from strategies.support_resistance import SupportResistance
    from strategies.breakout import BreakoutDetector
    from analysis.indicators import IndicatorEngine
    sr = SupportResistance()
    sr_data = sr.detect(df_ind)
    ind = IndicatorEngine.get_latest_values(df_ind)
    bd = BreakoutDetector()
    result = bd.detect(df_ind, sr_data, ind)
    assert "breakout_type" in result
    assert "confirmed" in result
    assert "quality_score" in result
    print(f"     → Breakout type: {result['breakout_type']} | "
          f"Confirmed: {result['confirmed']}")
    return True
test("Detect breakout conditions", t_breakout)

def t_trend():
    if df_ind is None:
        return False
    from strategies.breakout import TrendAnalyzer
    from analysis.indicators import IndicatorEngine
    ind = IndicatorEngine.get_latest_values(df_ind)
    ta = TrendAnalyzer()
    result = ta.analyze(df_ind, ind)
    assert "short_term" in result
    assert "regime" in result
    print(f"     → Regime: {result['regime']} | "
          f"Trends: {result['short_term']}/{result['medium_term']}/{result['long_term']}")
    return True
test("Multi-timeframe trend analysis", t_trend)

# ── Test 6: Risk Management ───────────────────────────────────
print("\n[6] RISK MANAGEMENT")

def t_risk():
    if df_ind is None:
        return False
    from analysis.indicators import IndicatorEngine
    from risk.manager import RiskManager
    ind = IndicatorEngine.get_latest_values(df_ind)
    rm = RiskManager(capital=100000)
    setup = rm.calculate_long_setup(
        ticker="NMDC.NS",
        entry=ind["close"],
        atr=ind["atr"],
    )
    assert setup.entry > 0
    assert setup.stop_loss < setup.entry
    assert setup.target_1 > setup.entry
    assert setup.target_2 > setup.target_1
    assert setup.quantity >= 1
    assert setup.rr_ratio_2 >= 1.0
    print(f"     → Entry: ₹{setup.entry} | Stop: ₹{setup.stop_loss} | "
          f"T2: ₹{setup.target_2}")
    print(f"     → Qty: {setup.quantity} | Risk: ₹{setup.risk_amount:,.0f} | "
          f"R/R: 1:{setup.rr_ratio_2:.1f}")
    return True
test("Position sizing and trade setup", t_risk)

# ── Test 7: Regime Detection ──────────────────────────────────
print("\n[7] REGIME DETECTION")

def t_regime():
    if df_ind is None:
        return False
    from analysis.indicators import IndicatorEngine
    from ai.regime import RegimeDetector
    ind = IndicatorEngine.get_latest_values(df_ind)
    rd = RegimeDetector()
    result = rd.detect(df_ind, ind)
    assert result.regime in [
        "strong_uptrend", "strong_downtrend", "weak_uptrend",
        "weak_downtrend", "ranging", "high_volatility", "breakout_watch"
    ]
    assert 0 <= result.confidence <= 1
    print(f"     → Regime: {result.regime} | Confidence: {result.confidence:.2f}")
    print(f"     → Bias: {result.adjustments.get('bias', 'neutral')}")
    return True
test("Market regime detection", t_regime)

# ── Test 8: Mini Backtest ─────────────────────────────────────
print("\n[8] BACKTESTING (mini run)")

def t_backtest_mini():
    if df_ind is None:
        return False
    from backtesting.engine import BacktestEngine
    engine = BacktestEngine(initial_capital=100000)
    # Use only last 120 bars for speed
    mini_df = df_ind.tail(120).copy()
    result = engine.run(mini_df, "NMDC.NS", warmup_bars=40)
    assert result.initial_capital == 100000
    assert isinstance(result.total_trades, int)
    assert isinstance(result.sharpe_ratio, float)
    print(f"     → Trades: {result.total_trades} | "
          f"Win Rate: {result.win_rate:.1f}% | "
          f"Sharpe: {result.sharpe_ratio:.3f}")
    print(f"     → Return: {result.total_return_pct:.2f}% | "
          f"Max DD: {result.max_drawdown_pct:.2f}%")
    return True
test("Mini backtest run (120 bars)", t_backtest_mini)

# ── Test 9: Portfolio ─────────────────────────────────────────
print("\n[9] PORTFOLIO TRACKER")

def t_portfolio():
    from portfolio.tracker import PortfolioTracker, Position
    import tempfile, os
    # Use temp file so we don't pollute real portfolio
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
        tmp_path = f.name

    try:
        pt = PortfolioTracker(portfolio_file=tmp_path)
        pos = Position(
            ticker="NMDC.NS", name="NMDC Ltd",
            direction="BUY", entry_price=230.0, quantity=10,
            stop_loss=220.0, target_1=245.0, target_2=260.0,
            entry_date="2024-01-01", strategy="Test",
            current_price=230.0,
        )
        added = pt.add_position(pos)
        assert added, "Failed to add position"

        pt.update_prices({"NMDC.NS": 240.0})
        summary = pt.get_summary()
        assert summary["open_positions"] == 1
        assert summary["unrealized_pnl"] > 0  # price went up

        trade = pt.close_position("NMDC.NS", 245.0, "target_1")
        assert trade is not None
        assert trade.pnl > 0  # profitable

        summary2 = pt.get_summary()
        assert summary2["open_positions"] == 0
        assert summary2["total_trades_closed"] == 1

        print(f"     → Add/update/close cycle complete")
        print(f"     → Trade P&L: ₹{trade.pnl:,.2f} ({trade.pnl_pct:.2f}%)")
        return True
    finally:
        os.unlink(tmp_path)
test("Portfolio add/update/close cycle", t_portfolio)

# ── Summary ───────────────────────────────────────────────────
passed = sum(1 for r in results if r[0] == PASS)
failed = sum(1 for r in results if r[0] == FAIL)
total = len(results)

print("\n" + "═"*55)
print(f"  RESULTS: {passed}/{total} passed | {failed} failed")

if failed > 0:
    print("\n  FAILURES:")
    for status, name, err in results:
        if status == FAIL:
            print(f"    ✗ {name}")
            if err:
                print(f"      → {err}")

print("═"*55)

if failed > 0:
    sys.exit(1)
else:
    print("\n  ✓ All tests passed. System is ready.")
    print("  Run: python v1_monitor.py --once\n")
    sys.exit(0)
