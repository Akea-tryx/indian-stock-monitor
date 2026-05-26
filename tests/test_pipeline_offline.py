"""
tests/test_pipeline_offline.py
Offline smoke test — runs the full analysis pipeline using synthetic data.
No network calls, no API keys needed. Safe for CI.
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd
import numpy as np

def make_synthetic_df(n=300, seed=42):
    np.random.seed(seed)
    dates = pd.bdate_range(end="2026-04-27", periods=n)
    price = 200.0
    prices = [price]
    for i in range(n - 1):
        trend = 0.0015 if i < 160 else -0.001
        price *= (1 + np.random.normal(trend, 0.018))
        prices.append(price)
    closes = np.array(prices).astype(float)
    opens = closes * (1 + np.random.normal(0, 0.006, n))
    highs = np.maximum(opens, closes) * (1 + np.abs(np.random.normal(0, 0.01, n)))
    lows = np.minimum(opens, closes) * (1 - np.abs(np.random.normal(0, 0.01, n)))
    vols = np.random.randint(8_000_000, 20_000_000, n).astype(float)
    return pd.DataFrame(
        {"Open": opens, "High": highs, "Low": lows, "Close": closes, "Volume": vols},
        index=dates,
    )


PASS, FAIL = "PASS", "FAIL"
results = []

def test(name, fn):
    try:
        fn()
        results.append((PASS, name))
        print(f"  ✓ {name}")
    except Exception as e:
        results.append((FAIL, name))
        print(f"  ✗ {name}: {e}")


df = make_synthetic_df()

print("\n── Offline Pipeline Tests ──────────────────────────")

def t_config():
    from config.settings import config
    assert "NMDC.NS" in config.WATCH_LIST
    assert config.RSI_PERIOD == 14
test("Config loads", t_config)

def t_indicators():
    from analysis.indicators import IndicatorEngine
    global df_ind, ind
    df_ind = IndicatorEngine.add_all(df)
    ind = IndicatorEngine.get_latest_values(df_ind)
    assert ind["close"] > 0
    assert 0 < ind["rsi"] < 100
    assert ind["atr"] > 0
test("Indicators compute", t_indicators)

def t_signals():
    from analysis.signals import SignalGenerator
    sig = SignalGenerator().generate("NMDC.NS", ind, "2026-04-27")
    assert sig.signal in ("BUY", "SELL", "HOLD")
    assert 0 <= sig.confidence <= 1
    assert len(sig.reasons) > 0
test("Signal generation", t_signals)

def t_sr():
    from strategies.support_resistance import SupportResistance
    sr = SupportResistance().detect(df_ind)
    assert sr["nearest_support"] < sr["current_price"]
    assert sr["nearest_resistance"] > sr["current_price"]
test("Support/Resistance detection", t_sr)

def t_breakout():
    from strategies.support_resistance import SupportResistance
    from strategies.breakout import BreakoutDetector, TrendAnalyzer
    sr = SupportResistance().detect(df_ind)
    bo = BreakoutDetector().detect(df_ind, sr, ind)
    trend = TrendAnalyzer().analyze(df_ind, ind)
    assert "breakout_type" in bo
    assert "regime" in trend
test("Breakout + Trend analysis", t_breakout)

def t_risk():
    from risk.manager import RiskManager
    rm = RiskManager(capital=100000)
    setup = rm.calculate_long_setup("NMDC.NS", ind["close"], ind["atr"])
    assert setup.stop_loss < setup.entry
    assert setup.target_2 > setup.target_1 > setup.entry
    assert setup.quantity >= 1
    assert setup.rr_ratio_2 >= 1.5
test("Risk manager / trade setup", t_risk)

def t_regime():
    from ai.regime import RegimeDetector
    regime = RegimeDetector().detect(df_ind, ind)
    valid = ["strong_uptrend","strong_downtrend","weak_uptrend",
             "weak_downtrend","ranging","high_volatility","breakout_watch"]
    assert regime.regime in valid
    assert 0 <= regime.confidence <= 1
test("Regime detection", t_regime)

def t_ai_fallback():
    from ai.reasoning import AIReasoner
    from analysis.signals import SignalGenerator
    from strategies.support_resistance import SupportResistance
    from strategies.breakout import TrendAnalyzer
    sr = SupportResistance().detect(df_ind)
    trend = TrendAnalyzer().analyze(df_ind, ind)
    sig = SignalGenerator().generate("NMDC.NS", ind, "2026-04-27")
    ai = AIReasoner()
    ai.enabled = False  # force fallback, no API key needed
    result = ai.analyze("NMDC.NS", sig.signal, sig.confidence, ind, sr, trend)
    assert "reasoning" in result
    assert -0.2 <= result["confidence_adjustment"] <= 0.2
test("AI fallback reasoning", t_ai_fallback)

def t_backtest():
    from backtesting.engine import BacktestEngine
    bt = BacktestEngine(initial_capital=100000).run(df_ind, "NMDC.NS", warmup_bars=60)
    assert isinstance(bt.total_trades, int)
    assert isinstance(bt.sharpe_ratio, float)
    assert isinstance(bt.max_drawdown_pct, float)
    assert len(bt.equity_curve) > 0
test("Backtest engine", t_backtest)

def t_portfolio():
    import tempfile
    from portfolio.tracker import PortfolioTracker, Position
    pt = PortfolioTracker(portfolio_file=tempfile.mktemp(suffix=".json"))
    pos = Position(
        ticker="NMDC.NS", name="NMDC", direction="BUY",
        entry_price=200.0, quantity=50, stop_loss=190.0,
        target_1=215.0, target_2=230.0,
        entry_date="2026-04-27", strategy="Test", current_price=200.0,
    )
    assert pt.add_position(pos)
    pt.update_prices({"NMDC.NS": 210.0})
    s = pt.get_summary()
    assert s["open_positions"] == 1
    assert s["unrealized_pnl"] > 0
    trade = pt.close_position("NMDC.NS", 210.0, "target_1")
    assert trade is not None and trade.pnl > 0
test("Portfolio lifecycle", t_portfolio)

def t_candlestick():
    from analysis.indicators import IndicatorEngine
    patterns = IndicatorEngine.detect_candlestick_patterns(df_ind)
    assert "doji" in patterns
    assert isinstance(patterns["doji"], bool)
test("Candlestick pattern detection", t_candlestick)

# ── Summary ──────────────────────────────────────────────────────
passed = sum(1 for s, _ in results if s == PASS)
failed = sum(1 for s, _ in results if s == FAIL)

print(f"\n{'─'*50}")
print(f"  {passed}/{len(results)} tests passed")
if failed:
    print("  FAILED:")
    for s, name in results:
        if s == FAIL:
            print(f"    ✗ {name}")
    sys.exit(1)
else:
    print("  All offline tests passed ✓")
    sys.exit(0)
