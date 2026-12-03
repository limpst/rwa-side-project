"""Market data: CSV loader and a synthetic regime-switching generator."""

from __future__ import annotations

import numpy as np
import pandas as pd

REQUIRED = ["open", "high", "low", "close", "volume"]


def load_csv(path: str) -> pd.DataFrame:
    """Load OHLCV from CSV. Needs a timestamp column (or index) plus open/high/low/close/volume."""
    df = pd.read_csv(path)
    df.columns = [c.strip().lower() for c in df.columns]
    ts_col = next((c for c in ("timestamp", "time", "date", "datetime") if c in df.columns), None)
    if ts_col is None:
        raise ValueError("CSV needs a timestamp/time/date/datetime column")
    ts = df[ts_col]
    if np.issubdtype(ts.dtype, np.number):
        unit = "ms" if ts.iloc[0] > 1e11 else "s"
        df.index = pd.to_datetime(ts, unit=unit, utc=True)
    else:
        df.index = pd.to_datetime(ts, utc=True)
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"CSV missing columns: {missing}")
    return df[REQUIRED].astype(float).sort_index()


def synthetic_ohlcv(
    n: int = 2000,
    start_price: float = 30_000.0,
    freq: str = "1h",
    seed: int | None = 42,
) -> pd.DataFrame:
    """Generate OHLCV that cycles through uptrend / range / downtrend / high-vol regimes.

    Useful for offline demos and tests when no exchange data is available.
    """
    rng = np.random.default_rng(seed)
    # (drift per bar, vol per bar) for each regime
    regimes = [(0.0008, 0.006), (0.0, 0.004), (-0.0008, 0.006), (0.0, 0.015)]
    block = max(n // 8, 1)
    rets = np.empty(n)
    mean_rev_anchor = 0.0
    level = 0.0
    for i in range(n):
        mu, sigma = regimes[(i // block) % len(regimes)]
        if mu == 0.0 and sigma < 0.01:  # range regime: pull back toward anchor
            if i % block == 0:
                mean_rev_anchor = level
            mu = -0.05 * (level - mean_rev_anchor)
        r = mu + sigma * rng.standard_normal()
        rets[i] = r
        level += r
    close = start_price * np.exp(np.cumsum(rets))
    open_ = np.concatenate([[start_price], close[:-1]])
    spread = np.abs(rng.normal(0, 0.003, n)) * close
    high = np.maximum(open_, close) + spread
    low = np.minimum(open_, close) - spread
    volume = rng.lognormal(mean=3.0, sigma=0.5, size=n) * (1 + 20 * np.abs(rets))
    idx = pd.date_range("2026-01-01", periods=n, freq=freq, tz="UTC")
    return pd.DataFrame(
        {"open": open_, "high": high, "low": low, "close": close, "volume": volume}, index=idx
    )


def add_synthetic_funding(
    df: pd.DataFrame, interval_hours: float = 8.0, seed: int | None = 0
) -> pd.DataFrame:
    """Add a `funding_rate` column (per bar) that leans with the trend and sometimes flips sign.

    Real perps typically settle every 8h at ~0.01% when neutral; positive when longs crowd in.
    """
    rng = np.random.default_rng(seed)
    bar_hours = pd.Series(df.index).diff().median().total_seconds() / 3600 if len(df) > 1 else 1.0
    momentum = df["close"].pct_change(48).fillna(0.0).to_numpy()
    per_interval = 0.0001 + 0.002 * momentum + rng.normal(0, 0.00005, len(df))
    out = df.copy()
    out["funding_rate"] = per_interval * (bar_hours / interval_hours)
    return out


def load_funding_csv(df: pd.DataFrame, path: str, interval_hours: float = 8.0) -> pd.DataFrame:
    """Merge exchange funding history (timestamp, funding_rate per settlement) onto OHLCV bars."""
    f = pd.read_csv(path)
    f.columns = [c.strip().lower() for c in f.columns]
    ts = f["timestamp"]
    unit = "ms" if np.issubdtype(ts.dtype, np.number) and ts.iloc[0] > 1e11 else None
    f.index = pd.to_datetime(ts, unit=unit, utc=True) if unit else pd.to_datetime(ts, utc=True)
    bar_hours = pd.Series(df.index).diff().median().total_seconds() / 3600
    rate = f["funding_rate"].astype(float).reindex(df.index, method="ffill").fillna(0.0)
    out = df.copy()
    out["funding_rate"] = rate * (bar_hours / interval_hours)
    return out
