"""Define: trading theses codified as rules.

Each strategy maps OHLCV bars to a *target position* in [-1, 1]
(1 = fully long, -1 = fully short, 0 = flat), decided on bar close.
The backtester applies it from the next bar to avoid look-ahead bias.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd


@dataclass
class Strategy:
    name: str = "base"
    params: dict = field(default_factory=dict)
    allow_short: bool = True
    # "price": P&L = position x price return. "funding": delta-neutral carry, P&L = position x funding.
    return_source: str = "price"
    legs: int = 1  # number of legs traded per position change (cost multiplier)

    def signal(self, df: pd.DataFrame) -> pd.Series:  # pragma: no cover - interface
        raise NotImplementedError

    def _clip(self, pos: pd.Series) -> pd.Series:
        lo = -1.0 if self.allow_short else 0.0
        return pos.clip(lo, 1.0).fillna(0.0)


@dataclass
class MACrossover(Strategy):
    """Trend following: long when fast MA > slow MA, short when below."""

    name: str = "ma_cross"
    params: dict = field(default_factory=lambda: {"fast": 20, "slow": 60})

    def signal(self, df: pd.DataFrame) -> pd.Series:
        fast = df["close"].rolling(self.params["fast"]).mean()
        slow = df["close"].rolling(self.params["slow"]).mean()
        pos = pd.Series(np.where(fast > slow, 1.0, -1.0), index=df.index)
        pos[slow.isna()] = 0.0
        return self._clip(pos)


@dataclass
class DonchianBreakout(Strategy):
    """Breakout: enter on N-bar high/low break, optionally confirmed by above-average volume.

    Exits when price crosses back through the shorter exit channel.
    """

    name: str = "breakout"
    params: dict = field(
        default_factory=lambda: {"entry": 40, "exit": 20, "volume_mult": 1.0}
    )

    def signal(self, df: pd.DataFrame) -> pd.Series:
        p = self.params
        hi = df["high"].rolling(p["entry"]).max().shift(1)
        lo = df["low"].rolling(p["entry"]).min().shift(1)
        ex_hi = df["high"].rolling(p["exit"]).max().shift(1)
        ex_lo = df["low"].rolling(p["exit"]).min().shift(1)
        vol_ok = df["volume"] >= p["volume_mult"] * df["volume"].rolling(p["entry"]).mean()

        close = df["close"].to_numpy()
        pos = np.zeros(len(df))
        cur = 0.0
        for i in range(len(df)):
            if np.isnan(hi.iloc[i]):
                pos[i] = 0.0
                continue
            if cur == 0.0:
                if close[i] > hi.iloc[i] and vol_ok.iloc[i]:
                    cur = 1.0
                elif close[i] < lo.iloc[i] and vol_ok.iloc[i] and self.allow_short:
                    cur = -1.0
            elif cur > 0 and close[i] < ex_lo.iloc[i]:
                cur = 0.0
            elif cur < 0 and close[i] > ex_hi.iloc[i]:
                cur = 0.0
            pos[i] = cur
        return self._clip(pd.Series(pos, index=df.index))


@dataclass
class MeanReversion(Strategy):
    """Range trading: fade z-score extremes, exit near the mean."""

    name: str = "mean_reversion"
    params: dict = field(default_factory=lambda: {"window": 30, "entry_z": 2.0, "exit_z": 0.5})

    def signal(self, df: pd.DataFrame) -> pd.Series:
        p = self.params
        mean = df["close"].rolling(p["window"]).mean()
        std = df["close"].rolling(p["window"]).std()
        z = ((df["close"] - mean) / std).to_numpy()
        pos = np.zeros(len(df))
        cur = 0.0
        for i, zi in enumerate(z):
            if np.isnan(zi):
                continue
            if cur == 0.0:
                if zi <= -p["entry_z"]:
                    cur = 1.0
                elif zi >= p["entry_z"] and self.allow_short:
                    cur = -1.0
            elif abs(zi) <= p["exit_z"]:
                cur = 0.0
            pos[i] = cur
        return self._clip(pd.Series(pos, index=df.index))


@dataclass
class VolTargeted(Strategy):
    """Dynamic risk wrapper: scales another strategy's position to a target volatility."""

    name: str = "vol_target"
    inner: Strategy = field(default_factory=MACrossover)
    params: dict = field(default_factory=lambda: {"target_vol": 0.01, "window": 48})

    def signal(self, df: pd.DataFrame) -> pd.Series:
        base = self.inner.signal(df)
        realized = df["close"].pct_change().rolling(self.params["window"]).std()
        scale = (self.params["target_vol"] / realized).clip(upper=1.0).fillna(0.0)
        return self._clip(base * scale)


@dataclass
class MATrend(Strategy):
    """Moving Average Trend: long above a single SMA, short below (daily-signal style)."""

    name: str = "ma_trend"
    params: dict = field(default_factory=lambda: {"window": 50})

    def signal(self, df: pd.DataFrame) -> pd.Series:
        sma = df["close"].rolling(self.params["window"]).mean()
        pos = pd.Series(np.where(df["close"] > sma, 1.0, -1.0), index=df.index)
        pos[sma.isna()] = 0.0
        return self._clip(pos)


@dataclass
class PriceChannel(DonchianBreakout):
    """Price Channel: Donchian breakout without a volume filter, long and short."""

    name: str = "price_channel"
    params: dict = field(default_factory=lambda: {"entry": 20, "exit": 10, "volume_mult": 0.0})


@dataclass
class TwoProfitTargets(Strategy):
    """Trend with Two Profit Targets — long only, few check-ins.

    Entry: fast SMA > slow SMA and close > slow SMA (fresh trend signal).
    Exits: sell half at +tp1, the rest at +tp2; stop-loss at -stop or when the trend fails.
    After a full exit it waits for the trend condition to reset before re-entering.
    """

    name: str = "two_profit_targets"
    allow_short: bool = False
    params: dict = field(
        default_factory=lambda: {"fast": 20, "slow": 100, "tp1": 0.03, "tp2": 0.06, "stop": 0.03}
    )

    def signal(self, df: pd.DataFrame) -> pd.Series:
        p = self.params
        c = df["close"]
        fast, slow = c.rolling(p["fast"]).mean(), c.rolling(p["slow"]).mean()
        trend = ((fast > slow) & (c > slow)).to_numpy()
        close = c.to_numpy()
        pos = np.zeros(len(df))
        cur, entry, armed = 0.0, 0.0, True
        for i in range(len(df)):
            if np.isnan(slow.iloc[i]):
                continue
            if not trend[i]:
                armed = True
            if cur == 0.0:
                if trend[i] and armed:
                    cur, entry, armed = 1.0, close[i], False
            else:
                gain = close[i] / entry - 1
                if gain <= -p["stop"] or not trend[i] or gain >= p["tp2"]:
                    cur = 0.0
                elif gain >= p["tp1"]:
                    cur = 0.5
            pos[i] = cur
        return self._clip(pd.Series(pos, index=df.index))


@dataclass
class FundingArbitrage(Strategy):
    """Perp funding-rate carry, delta-neutral (spot vs perp).

    +1 = long spot / short perp (collects positive funding),
    -1 = short spot / long perp (collects negative funding), 0 = flat.
    Needs a `funding_rate` column: funding per bar, as a fraction.
    """

    name: str = "funding_arb"
    return_source: str = "funding"
    legs: int = 2
    params: dict = field(default_factory=lambda: {"window": 72, "threshold": 0.00002})

    def signal(self, df: pd.DataFrame) -> pd.Series:
        """Enter when |avg funding| > threshold; hold until funding changes sign (hysteresis
        keeps the 2-leg trading costs from eating the carry)."""
        if "funding_rate" not in df:
            raise ValueError("funding_arb needs a 'funding_rate' column (see data.add_synthetic_funding)")
        f = df["funding_rate"].rolling(self.params["window"]).mean().to_numpy()
        th = self.params["threshold"]
        pos = np.zeros(len(df))
        cur = 0.0
        for i, fi in enumerate(f):
            if np.isnan(fi):
                continue
            if cur > 0 and fi <= 0 or cur < 0 and fi >= 0:
                cur = 0.0
            if cur == 0.0:
                if fi > th:
                    cur = 1.0
                elif fi < -th and self.allow_short:
                    cur = -1.0
            pos[i] = cur
        return self._clip(pd.Series(pos, index=df.index))


@dataclass
class RiskOff(Strategy):
    """Uncertain markets: de-risk and stay in cash."""

    name: str = "risk_off"

    def signal(self, df: pd.DataFrame) -> pd.Series:
        return pd.Series(0.0, index=df.index)


STRATEGIES: dict[str, type[Strategy]] = {
    "ma_cross": MACrossover,
    "ma_trend": MATrend,
    "breakout": DonchianBreakout,
    "price_channel": PriceChannel,
    "two_profit_targets": TwoProfitTargets,
    "mean_reversion": MeanReversion,
    "vol_target": VolTargeted,
    "funding_arb": FundingArbitrage,
    "risk_off": RiskOff,
}


def get_strategy(name: str, allow_short: bool | None = None, **params) -> Strategy:
    """Build a strategy. allow_short=None keeps the strategy's own default."""
    if name not in STRATEGIES:
        raise KeyError(f"unknown strategy {name!r}; choose from {sorted(STRATEGIES)}")
    strat = STRATEGIES[name]()
    if allow_short is not None:
        strat.allow_short = allow_short
    strat.params = {**strat.params, **params}
    return strat
