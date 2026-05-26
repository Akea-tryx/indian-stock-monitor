"""
alerts/telegram_bot.py
Sends formatted alerts via Telegram Bot API.
Uses requests (synchronous) for simplicity in V1.
"""
import requests
from datetime import datetime

from config.settings import config
from utils.logger import get_logger

logger = get_logger("alerts.telegram")

TELEGRAM_API = "https://api.telegram.org/bot{token}/{method}"


class TelegramAlert:
    """
    Sends messages to a Telegram chat.
    
    Setup:
    1. Create bot via @BotFather → get TELEGRAM_BOT_TOKEN
    2. Send /start to your bot, then get chat ID:
       https://api.telegram.org/bot<TOKEN>/getUpdates
    3. Set both in .env
    """

    def __init__(self, token: str = None, chat_id: str = None):
        self.token = token or config.TELEGRAM_BOT_TOKEN
        self.chat_id = chat_id or config.TELEGRAM_CHAT_ID
        self.enabled = bool(self.token and self.chat_id)

        if not self.enabled:
            logger.warning(
                "Telegram not configured. Set TELEGRAM_BOT_TOKEN and "
                "TELEGRAM_CHAT_ID in .env to enable alerts."
            )

    def send(self, message: str, parse_mode: str = "HTML") -> bool:
        """
        Send a message to the configured chat.
        
        Args:
            message: Text to send (supports HTML formatting)
            parse_mode: 'HTML' or 'Markdown'
        
        Returns:
            True if sent successfully
        """
        if not self.enabled:
            logger.info(f"[TELEGRAM DISABLED] Would send:\n{message}")
            return False

        url = TELEGRAM_API.format(token=self.token, method="sendMessage")
        payload = {
            "chat_id": self.chat_id,
            "text": message,
            "parse_mode": parse_mode,
            "disable_web_page_preview": True,
        }

        try:
            resp = requests.post(url, json=payload, timeout=10)
            resp.raise_for_status()
            logger.info(f"Telegram message sent (len={len(message)})")
            return True
        except requests.RequestException as e:
            logger.error(f"Telegram send failed: {e}")
            return False

    def send_signal_alert(self, signal, name: str = None) -> bool:
        """
        Format and send a signal alert.
        
        Args:
            signal: Signal object from SignalGenerator
            name: Human-readable stock name
        """
        stock_name = name or signal.ticker
        emoji = signal.emoji()
        conf_bar = self._confidence_bar(signal.confidence)

        reasons_text = "\n".join(f"  • {r}" for r in signal.reasons[:5])

        msg = (
            f"{emoji} <b>{signal.signal} Signal — {stock_name}</b>\n"
            f"{'─' * 35}\n"
            f"💰 <b>Price:</b> ₹{signal.price:,.2f}\n"
            f"📊 <b>Confidence:</b> {conf_bar} {signal.confidence*100:.0f}%\n"
            f"📈 <b>Score:</b> {signal.score:+.3f}\n"
            f"\n"
            f"<b>Reasons:</b>\n{reasons_text}\n"
            f"\n"
            f"🕐 {signal.timestamp}\n"
            f"<i>⚠️ For informational purposes only. Not financial advice.</i>"
        )

        return self.send(msg)

    def send_v2_trade_setup(self, setup: dict) -> bool:
        """
        Send a formatted V2 trade setup with levels and risk.
        
        Args:
            setup: TradeSetup dict from StrategyEngine
        """
        direction = setup.get("direction", "HOLD")
        emoji = {"BUY": "🟢", "SELL": "🔴", "HOLD": "🟡"}.get(direction, "⚪")
        name = setup.get("name", setup.get("ticker", ""))

        msg = (
            f"{emoji} <b>{direction} Setup — {name}</b>\n"
            f"{'═' * 35}\n"
            f"\n"
            f"<b>📍 Trade Levels</b>\n"
            f"  Entry:       ₹{setup.get('entry', 0):,.2f}\n"
            f"  Stop Loss:   ₹{setup.get('stop_loss', 0):,.2f}\n"
            f"  Target 1:    ₹{setup.get('target_1', 0):,.2f}\n"
            f"  Target 2:    ₹{setup.get('target_2', 0):,.2f}\n"
            f"\n"
            f"<b>⚖️ Risk/Reward</b>\n"
            f"  R:R Ratio:   1:{setup.get('rr_ratio', 0):.1f}\n"
            f"  Risk/trade:  ₹{setup.get('risk_amount', 0):,.0f}\n"
            f"  Qty (₹{setup.get('capital', 0)/1000:.0f}k): {setup.get('quantity', 0)}\n"
            f"\n"
            f"<b>📊 Strategy</b>\n"
            f"  {setup.get('strategy', 'N/A')}\n"
            f"  Confidence: {setup.get('confidence', 0)*100:.0f}%\n"
            f"\n"
            f"<b>🤖 AI Reasoning</b>\n"
            f"  {setup.get('ai_reasoning', 'N/A')}\n"
            f"\n"
            f"🕐 {setup.get('timestamp', '')}\n"
            f"<i>⚠️ Not financial advice.</i>"
        )

        return self.send(msg)

    def send_startup_message(self, tickers: list[str]) -> bool:
        """Send a startup notification."""
        ticker_list = "\n".join(f"  • {t}" for t in tickers)
        msg = (
            f"🚀 <b>Indian Stock Monitor Started</b>\n"
            f"{'─' * 30}\n"
            f"Monitoring:\n{ticker_list}\n"
            f"\n"
            f"Interval: {config.MONITOR_INTERVAL_MINUTES} minutes\n"
            f"Market hours: 9:15 AM – 3:30 PM IST\n"
            f"🕐 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
        )
        return self.send(msg)

    def send_error(self, error_msg: str) -> bool:
        """Send error notification."""
        msg = f"❌ <b>Monitor Error</b>\n\n{error_msg}"
        return self.send(msg)

    @staticmethod
    def _confidence_bar(confidence: float, length: int = 10) -> str:
        """Create a visual bar: ▓▓▓▓▓░░░░░"""
        filled = round(confidence * length)
        return "▓" * filled + "░" * (length - filled)


# ── Module-level singleton ─────────────────────────────────────────
telegram = TelegramAlert()
