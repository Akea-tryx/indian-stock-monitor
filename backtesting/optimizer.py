"""
backtesting/optimizer.py
Grid-search optimization for strategy parameters.

Tunes RSI thresholds, MA periods, ATR multiplier, etc.
Ranks by Sharpe ratio (not just return, to penalize high-risk strategies).

WARNING: Avoid overfitting — use walk-forward validation,
not in-sample optimization on the entire dataset.
"""
import itertools
from dataclasses import dataclass
from typing import Any

import pandas as pd

from backtesting.engine import BacktestEngine, BacktestResult
from analysis.indicators import IndicatorEngine
from config.settings import config
from utils.logger import get_logger

logger = get_logger("backtesting.optimizer")


@dataclass
class OptimizationResult:
    """Single parameter combination result."""
    params: dict
    sharpe_ratio: float
    total_return_pct: float
    win_rate: float
    max_drawdown_pct: float
    profit_factor: float
    total_trades: int
    score: float  # composite score

    def to_dict(self) -> dict:
        return {
            **self.params,
            "sharpe": round(self.sharpe_ratio, 3),
            "return_pct": round(self.total_return_pct, 2),
            "win_rate": round(self.win_rate, 1),
            "max_dd_pct": round(self.max_drawdown_pct, 2),
            "profit_factor": round(self.profit_factor, 2),
            "trades": self.total_trades,
            "score": round(self.score, 4),
        }


class StrategyOptimizer:
    """
    Grid-search optimizer for strategy parameters.

    Parameter grid is small by design to avoid:
    1. Overfitting to historical data
    2. Excessive compute time
    3. Curve-fitting illusion

    Best practice: Optimize on 2/3 of data, validate on remaining 1/3.
    """

    # Default parameter grid — adjust to expand search space
    DEFAULT_GRID = {
        "rsi_oversold": [25, 30, 35],
        "rsi_overbought": [65, 70, 75],
        "atr_multiplier": [1.2, 1.5, 2.0],
        "rr_ratio": [1.5, 2.0, 2.5],
    }

    def __init__(
        self,
        initial_capital: float = config.DEFAULT_CAPITAL,
        min_trades: int = 10,  # minimum trades to consider a result valid
    ):
        self.initial_capital = initial_capital
        self.min_trades = min_trades

    def optimize(
        self,
        df: pd.DataFrame,
        ticker: str,
        param_grid: dict = None,
        top_n: int = 5,
    ) -> list[OptimizationResult]:
        """
        Run grid search over parameter combinations.

        Args:
            df: Pre-loaded OHLCV DataFrame (WITHOUT indicators — we'll add fresh each run)
            ticker: Stock ticker
            param_grid: Dict of param_name → list of values to test
            top_n: Return top N results sorted by score

        Returns:
            List of OptimizationResult sorted by composite score (desc)
        """
        grid = param_grid or self.DEFAULT_GRID

        # Generate all combinations
        keys = list(grid.keys())
        values = list(grid.values())
        combinations = list(itertools.product(*values))

        logger.info(
            f"Optimizing {ticker} | "
            f"{len(combinations)} combinations | "
            f"{len(keys)} parameters"
        )

        results = []

        for i, combo in enumerate(combinations):
            params = dict(zip(keys, combo))

            try:
                result = self._run_with_params(df, ticker, params)
                if result and result.total_trades >= self.min_trades:
                    opt_result = self._score_result(params, result)
                    results.append(opt_result)
                    logger.debug(
                        f"[{i+1}/{len(combinations)}] {params} → "
                        f"Sharpe={result.sharpe_ratio:.3f} "
                        f"Return={result.total_return_pct:.1f}%"
                    )
            except Exception as e:
                logger.warning(f"Param combo {params} failed: {e}")

        # Sort by composite score
        results.sort(key=lambda x: x.score, reverse=True)

        logger.info(
            f"Optimization complete. "
            f"Best: {results[0].to_dict() if results else 'No valid results'}"
        )

        return results[:top_n]

    def walk_forward_validate(
        self,
        df: pd.DataFrame,
        ticker: str,
        best_params: dict,
        train_pct: float = 0.67,
    ) -> dict:
        """
        Validate best parameters on out-of-sample data.

        Args:
            df: Full OHLCV DataFrame
            ticker: Ticker
            best_params: Best parameter dict from optimize()
            train_pct: Fraction of data used for training

        Returns:
            dict with in-sample and out-of-sample results
        """
        n = len(df)
        split = int(n * train_pct)

        train_df = df.iloc[:split].copy()
        test_df = df.iloc[split:].copy()

        logger.info(
            f"Walk-forward: train={len(train_df)} bars, "
            f"test={len(test_df)} bars | params={best_params}"
        )

        in_sample = self._run_with_params(train_df, ticker, best_params)
        out_of_sample = self._run_with_params(test_df, ticker, best_params)

        return {
            "ticker": ticker,
            "params": best_params,
            "in_sample": in_sample.to_dict() if in_sample else None,
            "out_of_sample": out_of_sample.to_dict() if out_of_sample else None,
            "degradation": self._compute_degradation(in_sample, out_of_sample),
        }

    def compare_strategies(
        self,
        df: pd.DataFrame,
        ticker: str,
    ) -> pd.DataFrame:
        """
        Compare default parameters vs a few preset strategy variants.
        Returns a DataFrame for easy comparison.
        """
        strategies = {
            "Conservative": {
                "rsi_oversold": 25, "rsi_overbought": 75,
                "atr_multiplier": 2.0, "rr_ratio": 2.5
            },
            "Moderate": {
                "rsi_oversold": 30, "rsi_overbought": 70,
                "atr_multiplier": 1.5, "rr_ratio": 2.0
            },
            "Aggressive": {
                "rsi_oversold": 35, "rsi_overbought": 65,
                "atr_multiplier": 1.2, "rr_ratio": 1.5
            },
        }

        rows = []
        for name, params in strategies.items():
            result = self._run_with_params(df, ticker, params)
            if result:
                row = result.to_dict()
                row["strategy_variant"] = name
                rows.append(row)

        return pd.DataFrame(rows)

    # ── Internal ──────────────────────────────────────────────────

    def _run_with_params(
        self, df: pd.DataFrame, ticker: str, params: dict
    ) -> BacktestResult | None:
        """
        Run a backtest with given parameters by temporarily patching config.
        Uses a fresh IndicatorEngine and BacktestEngine with given params.
        """
        # Temporarily override config values
        orig_rsi_oversold = config.RSI_OVERSOLD
        orig_rsi_overbought = config.RSI_OVERBOUGHT

        try:
            # Apply params
            config.RSI_OVERSOLD = params.get("rsi_oversold", config.RSI_OVERSOLD)
            config.RSI_OVERBOUGHT = params.get("rsi_overbought", config.RSI_OVERBOUGHT)

            atr_mult = params.get("atr_multiplier", config.ATR_STOP_MULTIPLIER)
            rr = params.get("rr_ratio", config.DEFAULT_RR_RATIO)

            # Add indicators fresh
            enriched = IndicatorEngine.add_all(df)

            engine = BacktestEngine(
                initial_capital=self.initial_capital,
                atr_multiplier=atr_mult,
                rr_ratio=rr,
            )
            return engine.run(enriched, ticker, strategy_name=str(params))

        finally:
            # Restore config
            config.RSI_OVERSOLD = orig_rsi_oversold
            config.RSI_OVERBOUGHT = orig_rsi_overbought

    @staticmethod
    def _score_result(params: dict, result: BacktestResult) -> OptimizationResult:
        """
        Composite score = 0.4*Sharpe + 0.3*WinRate + 0.2*(1/MaxDD) + 0.1*PF
        Balances return, consistency, drawdown, and edge.
        """
        sharpe_norm = max(0, result.sharpe_ratio) / 3.0  # normalize to ~0-1
        win_norm = result.win_rate / 100.0
        dd_norm = max(0, 1 - result.max_drawdown_pct / 30.0)  # penalize >30% DD
        pf_norm = min(result.profit_factor, 3.0) / 3.0

        score = (
            0.40 * sharpe_norm
            + 0.30 * win_norm
            + 0.20 * dd_norm
            + 0.10 * pf_norm
        )

        return OptimizationResult(
            params=params,
            sharpe_ratio=result.sharpe_ratio,
            total_return_pct=result.total_return_pct,
            win_rate=result.win_rate,
            max_drawdown_pct=result.max_drawdown_pct,
            profit_factor=result.profit_factor,
            total_trades=result.total_trades,
            score=score,
        )

    @staticmethod
    def _compute_degradation(
        in_sample: BacktestResult, out_sample: BacktestResult
    ) -> dict:
        """Measure performance degradation from in-sample to out-of-sample."""
        if not in_sample or not out_sample:
            return {}

        return {
            "sharpe_degradation": round(
                in_sample.sharpe_ratio - out_sample.sharpe_ratio, 3
            ),
            "return_degradation_pct": round(
                in_sample.total_return_pct - out_sample.total_return_pct, 2
            ),
            "win_rate_degradation": round(
                in_sample.win_rate - out_sample.win_rate, 1
            ),
            "is_robust": (
                out_sample.sharpe_ratio > 0
                and out_sample.win_rate >= 40
                and out_sample.max_drawdown_pct <= 25
            ),
        }
