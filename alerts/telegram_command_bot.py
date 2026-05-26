"""
alerts/telegram_command_bot.py
Telegram Bot with command-based queries (Deployment Option A).

Commands:
  /start            — welcome message
  /analyze NMDC     — full analysis for a stock
  /quote NMDC       — quick price quote
  /signals          — all signals summary
  /portfolio        — portfolio summary
  /regime NMDC      — market regime for a stock
  /help             — command list

Setup:
  pip install python-telegram-bot==20.7
  Set TELEGRAM_BOT_TOKEN in .env
  Run: python alerts/telegram_command_bot.py
"""
import asyncio
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from telegram import Update
from telegram.ext import (
    Application, CommandHandler, ContextTypes, MessageHandler, filters
)
from telegram.constants import ParseMode

from config.settings import config
from data.fetcher import DataFetcher
from analysis.indicators import IndicatorEngine
from analysis.signals import SignalGenerator
from strategies.support_resistance import SupportResistance
from strategies.breakout import BreakoutDetector, TrendAnalyzer
from risk.manager import RiskManager
from ai.reasoning import AIReasoner
from ai.regime import RegimeDetector
from portfolio.tracker import PortfolioTracker
from utils.logger import get_logger

logger = get_logger("telegram.bot")

# ── Singletons ─────────────────────────────────────────────────────
fetcher = DataFetcher()
signal_gen = SignalGenerator()
sr_detector = SupportResistance()
breakout_detector = BreakoutDetector()
trend_analyzer = TrendAnalyzer()
risk_manager = RiskManager()
ai_reasoner = AIReasoner()
regime_detector = RegimeDetector()
portfolio = PortfolioTracker()

TICKER_ALIASES = {
    "NMDC": "NMDC.NS",
    "TATA": "TATASTEEL.NS",
    "TATASTEEL": "TATASTEEL.NS",
    "NMDC.NS": "NMDC.NS",
    "TATASTEEL.NS": "TATASTEEL.NS",
}


def resolve_ticker(arg: str) -> str | None:
    """Resolve user input to full NSE ticker."""
    if not arg:
        return None
    upper = arg.upper().strip()
    return TICKER_ALIASES.get(upper, upper + ".NS" if "." not in upper else upper)


async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    msg = (
        "🚀 <b>Indian Stock Monitor Bot</b>\n\n"
        "I monitor <b>NMDC Ltd</b> and <b>Tata Steel Ltd</b> on NSE.\n\n"
        "<b>Commands:</b>\n"
        "  /analyze [stock] — Full analysis + trade setup\n"
        "  /quote [stock]   — Quick price quote\n"
        "  /signals         — All signals summary\n"
        "  /regime [stock]  — Market regime detection\n"
        "  /portfolio       — Portfolio P&amp;L summary\n"
        "  /help            — This message\n\n"
        "Examples:\n"
        "  <code>/analyze NMDC</code>\n"
        "  <code>/analyze TATASTEEL</code>\n"
        "  <code>/quote NMDC</code>\n\n"
        "<i>Data from Yahoo Finance (15-min delayed during market hours)</i>"
    )
    await update.message.reply_text(msg, parse_mode=ParseMode.HTML)


async def cmd_help(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await cmd_start(update, ctx)


async def cmd_quote(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    args = ctx.args
    tickers = [resolve_ticker(a) for a in args] if args else config.WATCH_LIST

    msg = ""
    for ticker in tickers:
        try:
            quote = fetcher.get_quote(ticker)
            if "error" in quote:
                msg += f"❌ {ticker}: {quote['error']}\n"
                continue
            chg = quote.get("change_pct", 0)
            emoji = "📈" if chg >= 0 else "📉"
            msg += (
                f"{emoji} <b>{quote.get('name', ticker)}</b>\n"
                f"   ₹{quote['price']:,.2f}  {'+' if chg >= 0 else ''}{chg:.2f}%\n"
                f"   Vol: {quote['volume']:,} | Avg: {quote.get('avg_volume', 0):,}\n\n"
            )
        except Exception as e:
            msg += f"❌ Error for {ticker}: {e}\n"

    await update.message.reply_text(msg or "No data", parse_mode=ParseMode.HTML)


async def cmd_signals(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("⏳ Fetching signals...", parse_mode=ParseMode.HTML)

    results = []
    for ticker in config.WATCH_LIST:
        result = _run_analysis(ticker)
        if result:
            results.append(result)

    if not results:
        await update.message.reply_text("❌ Could not fetch signals", parse_mode=ParseMode.HTML)
        return

    lines = ["📊 <b>SIGNALS SUMMARY</b>\n" + "─" * 30]
    for r in results:
        emoji = {"BUY": "🟢", "SELL": "🔴", "HOLD": "🟡"}.get(r["signal"], "⚪")
        conf_bar = "▓" * round(r["confidence"] * 10) + "░" * (10 - round(r["confidence"] * 10))
        lines.append(
            f"{emoji} <b>{r['name']}</b>\n"
            f"   ₹{r['price']:,.2f} | {r['signal']} | {conf_bar} {r['confidence']*100:.0f}%\n"
            f"   RSI: {r['indicators'].get('rsi', 0):.1f} | "
            f"ADX: {r['indicators'].get('adx', 0):.1f} | "
            f"Vol: {r['indicators'].get('volume_ratio', 0):.1f}x\n"
        )

    await update.message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML)


async def cmd_analyze(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    args = ctx.args
    if not args:
        await update.message.reply_text(
            "Usage: <code>/analyze NMDC</code> or <code>/analyze TATASTEEL</code>",
            parse_mode=ParseMode.HTML
        )
        return

    ticker = resolve_ticker(args[0])
    name = config.STOCK_NAMES.get(ticker, ticker)

    await update.message.reply_text(
        f"⏳ Analyzing <b>{name}</b>...", parse_mode=ParseMode.HTML
    )

    result = _run_analysis(ticker, full=True)
    if not result:
        await update.message.reply_text(f"❌ Analysis failed for {ticker}", parse_mode=ParseMode.HTML)
        return

    direction = result["signal"]
    emoji = {"BUY": "🟢", "SELL": "🔴", "HOLD": "🟡"}.get(direction, "⚪")
    conf = result["confidence"]
    conf_bar = "▓" * round(conf * 10) + "░" * (10 - round(conf * 10))
    ind = result["indicators"]
    sr = result["sr_data"]
    trend = result["trend"]
    ts = result.get("trade_setup")
    ai = result.get("ai", {})
    regime = result.get("regime", {})

    # Top section
    msg = (
        f"{emoji} <b>{direction} — {name}</b>\n"
        f"{'═' * 35}\n\n"
        f"💰 <b>Price:</b> ₹{result['price']:,.2f}\n"
        f"📊 <b>Confidence:</b> {conf_bar} {conf*100:.0f}%\n"
        f"🗺️ <b>Regime:</b> {regime.get('label', 'Unknown')}\n"
        f"\n"
        f"<b>📈 Indicators</b>\n"
        f"  RSI(14):  {ind.get('rsi', 0):.1f}\n"
        f"  ADX:      {ind.get('adx', 0):.1f}\n"
        f"  EMA20:    ₹{ind.get('ema_20', 0):,.2f}\n"
        f"  EMA50:    ₹{ind.get('ema_50', 0):,.2f}\n"
        f"  EMA200:   ₹{ind.get('ema_200', 0):,.2f}\n"
        f"  Vol Ratio:{ind.get('volume_ratio', 0):.1f}x\n"
        f"\n"
        f"<b>🎯 S/R Levels</b>\n"
        f"  Support:    ₹{sr.get('nearest_support', 0):,.2f} "
        f"({sr.get('support_distance_pct', 0):.1f}% below)\n"
        f"  Resistance: ₹{sr.get('nearest_resistance', 0):,.2f} "
        f"({sr.get('resistance_distance_pct', 0):.1f}% above)\n"
        f"\n"
        f"<b>📐 Trend</b>: "
        f"{trend.get('short_term','?')} → "
        f"{trend.get('medium_term','?')} → "
        f"{trend.get('long_term','?')}\n"
    )

    # Trade setup
    if ts:
        msg += (
            f"\n<b>📍 Trade Setup ({ts['direction']})</b>\n"
            f"  Entry:    ₹{ts['entry']:,.2f}\n"
            f"  Stop:     ₹{ts['stop_loss']:,.2f} (-{ts['stop_loss_pct']:.1f}%)\n"
            f"  Target 1: ₹{ts['target_1']:,.2f} (+{ts['target_1_pct']:.1f}%)\n"
            f"  Target 2: ₹{ts['target_2']:,.2f}\n"
            f"  R/R:      1:{ts['rr_ratio']:.1f}\n"
            f"  Qty:      {ts['quantity']} shares\n"
            f"  Risk:     ₹{ts['risk_amount']:,.0f}\n"
        )

    # AI reasoning
    if ai.get("reasoning"):
        msg += (
            f"\n<b>🤖 AI Analysis</b>\n"
            f"  {ai['reasoning']}\n"
        )
        if ai.get("risks"):
            msg += f"  <i>Risks: {', '.join(ai['risks'][:2])}</i>\n"

    msg += f"\n🕐 {result['timestamp']}\n<i>⚠️ Not financial advice.</i>"

    await update.message.reply_text(msg, parse_mode=ParseMode.HTML)


async def cmd_regime(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    args = ctx.args
    if not args:
        await update.message.reply_text("Usage: <code>/regime NMDC</code>", parse_mode=ParseMode.HTML)
        return

    ticker = resolve_ticker(args[0])
    result = _run_analysis(ticker, full=False)
    if not result:
        await update.message.reply_text(f"❌ Failed for {ticker}", parse_mode=ParseMode.HTML)
        return

    regime = result.get("regime", {})
    ind = result["indicators"]

    msg = (
        f"🗺️ <b>Market Regime — {result['name']}</b>\n\n"
        f"<b>Regime:</b> {regime.get('label', 'Unknown')}\n"
        f"<b>Bias:</b> {regime.get('bias', 'neutral').upper()}\n\n"
        f"<b>Strategy Note:</b>\n{regime.get('description', 'N/A')}\n\n"
        f"<b>Key Metrics:</b>\n"
        f"  ADX: {ind.get('adx', 0):.1f}\n"
        f"  ATR%: {ind.get('atr_pct', 0):.2f}%\n"
    )
    await update.message.reply_text(msg, parse_mode=ParseMode.HTML)


async def cmd_portfolio(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    summary = portfolio.get_summary()
    positions = summary.get("positions", [])

    msg = (
        f"💼 <b>Portfolio Summary</b>\n"
        f"{'─' * 30}\n"
        f"Open Positions: {summary['open_positions']}\n"
        f"Closed Trades:  {summary['total_trades_closed']}\n"
        f"Win Rate:       {summary['win_rate']:.1f}%\n\n"
        f"Realized P&amp;L:   ₹{summary['realized_pnl']:+,.2f}\n"
        f"Unrealized:     ₹{summary['unrealized_pnl']:+,.2f}\n"
        f"<b>Total P&amp;L:     ₹{summary['total_pnl']:+,.2f}</b>\n"
    )

    if positions:
        msg += "\n<b>Open Positions:</b>\n"
        for p in positions:
            pnl_sym = "+" if p["unrealized"] >= 0 else ""
            msg += (
                f"  {p['name']}: {p['direction']} ₹{p['entry']:,.2f} → "
                f"₹{p['current']:,.2f} | "
                f"{pnl_sym}₹{p['unrealized']:,.0f}\n"
            )

    await update.message.reply_text(msg, parse_mode=ParseMode.HTML)


async def unknown_command(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Unknown command. Type /help for available commands.",
        parse_mode=ParseMode.HTML
    )


# ── Core analysis runner (sync wrapper) ───────────────────────────

def _run_analysis(ticker: str, full: bool = True) -> dict | None:
    """Run analysis pipeline synchronously for bot handlers."""
    try:
        from datetime import datetime
        import pytz
        IST = pytz.timezone(config.TIMEZONE)
        timestamp = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST")

        df = fetcher.get_daily(ticker, days=180)
        if df is None or len(df) < 60:
            return None

        df = IndicatorEngine.add_all(df)
        ind = IndicatorEngine.get_latest_values(df)
        signal = signal_gen.generate(ticker, ind, timestamp)
        sr_data = sr_detector.detect(df)
        trend = trend_analyzer.analyze(df, ind)
        regime = regime_detector.detect(df, ind) if full else None

        trade_setup = None
        if signal.signal == "BUY" and full:
            ts = risk_manager.calculate_long_setup(
                ticker=ticker, entry=ind["close"], atr=ind["atr"],
                nearest_support=sr_data.get("nearest_support"),
                nearest_resistance=sr_data.get("nearest_resistance"),
            )
            if risk_manager.validate_rr(ts):
                trade_setup = ts.to_dict()
        elif signal.signal == "SELL" and full:
            ts = risk_manager.calculate_short_setup(
                ticker=ticker, entry=ind["close"], atr=ind["atr"],
                nearest_support=sr_data.get("nearest_support"),
                nearest_resistance=sr_data.get("nearest_resistance"),
            )
            if risk_manager.validate_rr(ts):
                trade_setup = ts.to_dict()

        ai_result = {}
        if full:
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
            "signal": signal.signal,
            "confidence": round(final_conf, 3),
            "price": ind["close"],
            "timestamp": timestamp,
            "indicators": ind,
            "sr_data": sr_data,
            "trend": trend,
            "regime": regime.to_dict() if regime else {},
            "trade_setup": trade_setup,
            "ai": {
                "reasoning": ai_result.get("reasoning", ""),
                "risks": ai_result.get("key_risks", []),
                "recommendation": ai_result.get("recommendation", ""),
            },
        }
    except Exception as e:
        logger.error(f"Analysis failed for {ticker}: {e}", exc_info=True)
        return None


# ── Main ──────────────────────────────────────────────────────────

def main():
    if not config.TELEGRAM_BOT_TOKEN:
        logger.error("TELEGRAM_BOT_TOKEN not set in .env")
        sys.exit(1)

    logger.info("Starting Telegram command bot...")

    app = Application.builder().token(config.TELEGRAM_BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CommandHandler("quote", cmd_quote))
    app.add_handler(CommandHandler("signals", cmd_signals))
    app.add_handler(CommandHandler("analyze", cmd_analyze))
    app.add_handler(CommandHandler("regime", cmd_regime))
    app.add_handler(CommandHandler("portfolio", cmd_portfolio))
    app.add_handler(MessageHandler(filters.COMMAND, unknown_command))

    logger.info("Bot running. Send /start to begin.")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
