"""Every market regime, matched with the right playbook.

Start from what you see — a price trend, a range, a volatility spike, or a shift in
funding rates — and map it to strategies that fit.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

PLAYBOOK = {
    "uptrend": {
        "approach": "Trend following and breakouts",
        "strategies": ["ma_cross", "breakout", "two_profit_targets", "ma_trend"],
    },
    "downtrend": {
        "approach": "Trend following and breakouts (short side)",
        "strategies": ["ma_cross", "price_channel", "ma_trend"],
    },
    "range": {
        "approach": "Mean reversion and range trading",
        "strategies": ["mean_reversion"],
    },
    "high_volatility": {
        "approach": "Volatility & dynamic risk controls",
        "strategies": ["vol_target"],
    },
    "funding_shift": {
        "approach": "Perp funding rate arbitrage",
        "strategies": ["funding_arb"],
    },
    "uncertain": {
        "approach": "De-risk, hedge, or stay in cash",
        "strategies": ["risk_off"],
    },
}


def _trend_stats(close: pd.Series) -> tuple[float, float, float]:
    y = np.log(close.to_numpy())
    x = np.arange(len(y))
    slope, intercept = np.polyfit(x, y, 1)
    resid = y - (slope * x + intercept)
    se = resid.std(ddof=2) / np.sqrt(((x - x.mean()) ** 2).sum())
    t = slope / se if se > 0 else 0.0
    path = np.abs(np.diff(y)).sum()
    er = abs(y[-1] - y[0]) / path if path > 0 else 0.0  # Kaufman efficiency ratio
    return float(slope), float(t), float(er)


def funding_flipped(df: pd.DataFrame, window: int = 24) -> bool:
    """True when the recent average funding has the opposite sign to the window before it."""
    if "funding_rate" not in df or len(df) < 2 * window:
        return False
    recent = df["funding_rate"].iloc[-window:].mean()
    prior = df["funding_rate"].iloc[-2 * window : -window].mean()
    return bool(np.sign(recent) != np.sign(prior) and recent != 0 and prior != 0)


def detect_regime(df: pd.DataFrame, window: int = 100, vol_window: int = 500) -> str:
    """Classify the latest `window` bars.

    Order of checks:
      1. funding_shift   — funding rate sign flipped recently (needs `funding_rate`)
      2. high_volatility — recent realized vol > 1.5x its longer-run median
      3. uptrend/downtrend — |t-stat of log-price slope| > 10 and efficiency ratio > 0.15
      4. range           — efficiency ratio <= 0.08 (price goes nowhere, choppy)
      5. uncertain       — none of the above
    """
    if funding_flipped(df):
        return "funding_shift"
    rets = np.log(df["close"]).diff()
    recent_vol = rets.iloc[-window:].std()
    long_vol = rets.rolling(window).std().iloc[-vol_window:].median()
    if long_vol and recent_vol > 1.5 * long_vol:
        return "high_volatility"
    slope, t, er = _trend_stats(df["close"].iloc[-window:])
    if abs(t) > 10 and er > 0.15:
        return "uptrend" if slope > 0 else "downtrend"
    if er <= 0.08:
        return "range"
    return "uncertain"


def suggest_strategies(df: pd.DataFrame) -> tuple[str, list[str]]:
    regime = detect_regime(df)
    return regime, PLAYBOOK[regime]["strategies"]


def regime_timeline(df: pd.DataFrame, step: int = 100, window: int = 100) -> pd.Series:
    """Regime label every `step` bars — to see which playbook applied when."""
    labels = {}
    for end in range(window, len(df) + 1, step):
        labels[df.index[end - 1]] = detect_regime(df.iloc[:end], window=window)
    return pd.Series(labels, name="regime")
