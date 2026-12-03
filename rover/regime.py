"""Match the current market regime to a playbook."""

from __future__ import annotations

import numpy as np
import pandas as pd

PLAYBOOK = {
    "uptrend": ["ma_cross", "breakout"],
    "downtrend": ["ma_cross", "breakout"],
    "range": ["mean_reversion"],
    "high_volatility": ["vol_target"],
}


def detect_regime(df: pd.DataFrame, window: int = 100, vol_window: int = 500) -> str:
    """Classify the latest `window` bars as uptrend / downtrend / range / high_volatility.

    - High volatility: recent realized vol is > 1.5x its longer-run median.
    - Trend: |t-stat of the log-price slope| is large and price efficiency is high.
    - Otherwise: range.
    """
    close = df["close"].iloc[-window:]
    rets = np.log(df["close"]).diff()
    recent_vol = rets.iloc[-window:].std()
    long_vol = rets.rolling(window).std().iloc[-vol_window:].median()
    if long_vol and recent_vol > 1.5 * long_vol:
        return "high_volatility"

    y = np.log(close.to_numpy())
    x = np.arange(len(y))
    slope, intercept = np.polyfit(x, y, 1)
    resid = y - (slope * x + intercept)
    se = resid.std(ddof=2) / np.sqrt(((x - x.mean()) ** 2).sum())
    t = slope / se if se > 0 else 0.0
    # efficiency ratio: net move / path length (1 = straight line, ~0 = choppy)
    path = np.abs(np.diff(y)).sum()
    er = abs(y[-1] - y[0]) / path if path > 0 else 0.0

    if abs(t) > 10 and er > 0.15:
        return "uptrend" if slope > 0 else "downtrend"
    return "range"


def suggest_strategies(df: pd.DataFrame) -> tuple[str, list[str]]:
    regime = detect_regime(df)
    return regime, PLAYBOOK[regime]
