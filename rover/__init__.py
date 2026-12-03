"""rover — minimal Define → Backtest → Execute → Refine quant toolkit."""

from .backtest import BacktestConfig, BacktestResult, run_backtest
from .data import load_csv, synthetic_ohlcv
from .regime import detect_regime, suggest_strategies
from .strategies import STRATEGIES, get_strategy

__all__ = [
    "BacktestConfig",
    "BacktestResult",
    "run_backtest",
    "load_csv",
    "synthetic_ohlcv",
    "detect_regime",
    "suggest_strategies",
    "STRATEGIES",
    "get_strategy",
]

__version__ = "0.1.0"
