"""
ai/reasoning.py
AI Reasoning Layer — Uses Claude API to interpret signals.

KEY DESIGN PRINCIPLE:
The AI does NOT generate signals. It INTERPRETS them.
Input: pre-computed technical signals + market context
Output: reasoning, confidence adjustment, risk commentary

This prevents hallucination of prices/patterns and ensures
the AI adds qualitative reasoning on top of quantitative analysis.
"""
import json
from datetime import datetime

import anthropic

from config.settings import config
from utils.logger import get_logger

logger = get_logger("ai.reasoning")


class AIReasoner:
    """
    Wraps Claude API for signal interpretation.
    
    Falls back gracefully if API key is not configured.
    """

    SYSTEM_PROMPT = """You are a senior quantitative trader and market analyst specializing in Indian equities (NSE/BSE). 

Your job is to interpret pre-computed technical signals and provide:
1. Clear reasoning for the signal (2-3 sentences)
2. Key risks to watch
3. Confidence adjustment (-0.2 to +0.2 to modify the base confidence)
4. Market context

STRICT RULES:
- Do NOT contradict the quantitative signal without strong reason
- Be specific about price levels mentioned
- Always mention key risk factors
- Keep reasoning concise (under 100 words)
- Output ONLY valid JSON, no markdown, no preamble

Output format:
{
  "reasoning": "string (2-3 sentences)",
  "key_risks": ["risk1", "risk2"],
  "confidence_adjustment": float (-0.2 to 0.2),
  "market_context": "string (1 sentence)",
  "recommendation": "string (1 actionable sentence)"
}"""

    def __init__(self):
        self.enabled = bool(config.ANTHROPIC_API_KEY)
        if self.enabled:
            self.client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
            logger.info("AI Reasoning layer initialized (Claude API)")
        else:
            logger.warning(
                "ANTHROPIC_API_KEY not set. AI reasoning disabled. "
                "Set in .env to enable."
            )

    def analyze(
        self,
        ticker: str,
        signal_type: str,
        confidence: float,
        indicators: dict,
        sr_data: dict,
        trend_data: dict,
        trade_setup: dict = None,
    ) -> dict:
        """
        Get AI interpretation of a technical signal.
        
        Args:
            ticker: e.g. 'NMDC.NS'
            signal_type: 'BUY', 'SELL', or 'HOLD'
            confidence: base confidence from signal engine (0–1)
            indicators: dict from IndicatorEngine.get_latest_values()
            sr_data: dict from SupportResistance.detect()
            trend_data: dict from TrendAnalyzer.analyze()
            trade_setup: optional TradeSetup dict
        
        Returns:
            dict with reasoning, risks, confidence_adjustment, etc.
            Returns fallback dict if API unavailable.
        """
        if not self.enabled:
            return self._fallback_response(signal_type, indicators)

        prompt = self._build_prompt(
            ticker, signal_type, confidence, indicators,
            sr_data, trend_data, trade_setup
        )

        try:
            logger.info(f"Requesting AI analysis for {ticker} ({signal_type})")

            message = self.client.messages.create(
                model="claude-sonnet-4-20250514",
                max_tokens=500,
                system=self.SYSTEM_PROMPT,
                messages=[{"role": "user", "content": prompt}],
            )

            raw = message.content[0].text.strip()

            # Strip JSON fences if present
            if raw.startswith("```"):
                raw = raw.split("```")[1]
                if raw.startswith("json"):
                    raw = raw[4:]
            raw = raw.strip()

            result = json.loads(raw)

            # Clamp confidence adjustment
            adj = float(result.get("confidence_adjustment", 0))
            result["confidence_adjustment"] = max(-0.2, min(0.2, adj))

            logger.info(
                f"AI analysis complete for {ticker}: "
                f"adj={result['confidence_adjustment']:+.2f}"
            )
            return result

        except json.JSONDecodeError as e:
            logger.error(f"AI response not valid JSON: {e}\nRaw: {raw[:200]}")
            return self._fallback_response(signal_type, indicators)
        except anthropic.APIError as e:
            logger.error(f"Claude API error: {e}")
            return self._fallback_response(signal_type, indicators)
        except Exception as e:
            logger.error(f"AI reasoning failed: {e}", exc_info=True)
            return self._fallback_response(signal_type, indicators)

    def _build_prompt(
        self,
        ticker: str,
        signal_type: str,
        confidence: float,
        indicators: dict,
        sr_data: dict,
        trend_data: dict,
        trade_setup: dict,
    ) -> str:
        """Build the analysis prompt with all context."""
        name = config.STOCK_NAMES.get(ticker, ticker)

        return f"""Analyze this {signal_type} signal for {name} ({ticker}).

TECHNICAL INDICATORS:
- Price: ₹{indicators.get('close', 0):,.2f}
- RSI (14): {indicators.get('rsi', 0):.1f}
- EMA 20/50/200: ₹{indicators.get('ema_20', 0):,.2f} / ₹{indicators.get('ema_50', 0):,.2f} / ₹{indicators.get('ema_200', 0):,.2f}
- MACD: {indicators.get('macd', 0):.4f} (Signal: {indicators.get('macd_signal', 0):.4f})
- Volume Ratio: {indicators.get('volume_ratio', 0):.1f}x average
- ADX: {indicators.get('adx', 0):.1f}
- ATR: ₹{indicators.get('atr', 0):.2f} ({indicators.get('atr_pct', 0):.1f}% of price)

SUPPORT & RESISTANCE:
- Nearest Support: ₹{sr_data.get('nearest_support', 0):,.2f} ({sr_data.get('support_distance_pct', 0):.1f}% below)
- Nearest Resistance: ₹{sr_data.get('nearest_resistance', 0):,.2f} ({sr_data.get('resistance_distance_pct', 0):.1f}% above)

TREND ANALYSIS:
- Short-term: {trend_data.get('short_term', 'unknown')}
- Medium-term: {trend_data.get('medium_term', 'unknown')}
- Long-term: {trend_data.get('long_term', 'unknown')}
- Market Regime: {trend_data.get('regime', 'unknown')}
- Trend Alignment: {trend_data.get('alignment_score', 0):.2f}

SIGNAL: {signal_type} | Base Confidence: {confidence*100:.0f}%

{f"PROPOSED TRADE: Entry ₹{trade_setup.get('entry', 0):,.2f} | Stop ₹{trade_setup.get('stop_loss', 0):,.2f} | T1 ₹{trade_setup.get('target_1', 0):,.2f} | T2 ₹{trade_setup.get('target_2', 0):,.2f} | R/R 1:{trade_setup.get('rr_ratio', 0):.1f}" if trade_setup else ""}

Provide your analysis in the specified JSON format."""

    @staticmethod
    def _fallback_response(signal_type: str, indicators: dict) -> dict:
        """
        Fallback when AI is unavailable.
        Uses simple rule-based reasoning.
        """
        rsi = indicators.get("rsi", 50)
        vol_ratio = indicators.get("volume_ratio", 1.0)
        adx = indicators.get("adx", 20)

        if signal_type == "BUY":
            reasoning = (
                f"Technical indicators show bullish momentum with RSI at {rsi:.1f}. "
                f"Volume is {vol_ratio:.1f}x average, "
                f"{'confirming' if vol_ratio > 1.5 else 'with moderate'} conviction. "
                f"ADX of {adx:.1f} suggests {'trending' if adx > 25 else 'ranging'} conditions."
            )
            risks = ["Market reversal if volume doesn't sustain", "Broader market weakness"]
            adjustment = 0.0
        elif signal_type == "SELL":
            reasoning = (
                f"Technical indicators show bearish pressure with RSI at {rsi:.1f}. "
                f"Volume is {vol_ratio:.1f}x average. "
                f"Consider reducing exposure or waiting for confirmation."
            )
            risks = ["Short-covering bounce", "Support level holding"]
            adjustment = 0.0
        else:
            reasoning = (
                "Mixed technical signals. No clear directional bias. "
                "Wait for a stronger setup before entering a position."
            )
            risks = ["Range-bound chop", "False breakout"]
            adjustment = 0.0

        return {
            "reasoning": reasoning,
            "key_risks": risks,
            "confidence_adjustment": adjustment,
            "market_context": "Analysis based on technical indicators only (AI layer disabled).",
            "recommendation": f"Monitor for signal confirmation before acting on {signal_type} signal.",
        }
