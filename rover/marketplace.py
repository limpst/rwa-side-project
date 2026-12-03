"""Strategy marketplace: inspect, compare, match to your style, then deploy.

Each card carries the rules in words, the market and timeframe it was built for,
and a risk label, so you can compare rules, trade frequency and drawdown before
choosing. `match()` turns a plain-language description of your style into ranked
suggestions with an explanation of entries and exits.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import pandas as pd

from .backtest import BacktestConfig, run_backtest
from .strategies import get_strategy


@dataclass
class StrategyCard:
    key: str
    title: str
    style: str  # Momentum / Mean reversion / Pullback / Breakout / Carry / Risk-off
    timeframe: str
    markets: list[str]
    risk: str  # "High risk" / "Regime specific" / "Moderate" / "Low"
    entries: str
    exits: str
    long_only: bool = False
    check_ins: str = "medium"  # how often you need to look: low / medium / high
    tags: set[str] = field(default_factory=set)
    params: dict = field(default_factory=dict)

    def build(self):
        return get_strategy(self.key, allow_short=not self.long_only, **self.params)


CATALOG: list[StrategyCard] = [
    StrategyCard(
        "two_profit_targets", "BTC Trend and Two Profit Targets", "Momentum", "1 hour",
        ["BTC"], "Moderate",
        "Long when the fast SMA is above the slow SMA and price is above the slow SMA.",
        "Sells half at +3%, the rest at +6%; stop at -3% or when the trend fails.",
        long_only=True, check_ins="low",
        tags={"btc", "trend", "long", "fewer", "few", "busy", "profit", "target"},
    ),
    StrategyCard(
        "price_channel", "Price Channel", "Breakout", "1 day", ["BTC", "ETH", "SOL"],
        "Regime specific",
        "Long above the 20-bar high, short below the 20-bar low.",
        "Exits when price crosses the opposite 10-bar channel.",
        check_ins="low", tags={"daily", "short", "breakout", "trend", "channel"},
    ),
    StrategyCard(
        "ma_trend", "Moving Average Trend", "Momentum", "1 day", ["BTC", "ETH", "SOL"],
        "Regime specific",
        "Long above the 50-bar SMA, short below it.",
        "Flips when price crosses the SMA.",
        check_ins="low", tags={"daily", "short", "trend", "moving", "average"},
    ),
    StrategyCard(
        "ma_cross", "Moving Average Crossover", "Momentum", "1 hour", ["BTC", "ETH"],
        "Moderate",
        "Long when the 20-bar SMA is above the 60-bar SMA, short when below.",
        "Flips on the opposite cross.",
        tags={"trend", "crossover", "short", "momentum"},
    ),
    StrategyCard(
        "breakout", "Volume-Confirmed Breakout", "Breakout", "1 hour", ["BTC", "ETH", "HYPE"],
        "High risk",
        "Enters on a 40-bar high/low break only with above-average volume.",
        "Exits on the opposite 20-bar channel.",
        tags={"breakout", "volume", "trend", "short"},
    ),
    StrategyCard(
        "mean_reversion", "Z-Score Range Fade", "Mean reversion", "3 min – 1 hour",
        ["BTC", "ETH", "HYPE"], "High risk",
        "Buys at z ≤ -2, sells short at z ≥ +2 versus the 30-bar mean.",
        "Closes when |z| ≤ 0.5.",
        check_ins="high", tags={"range", "ranging", "mean", "reversion", "chop", "sideways"},
    ),
    StrategyCard(
        "vol_target", "Volatility-Targeted Trend", "Momentum", "1 hour", ["BTC", "ETH", "SOL"],
        "Moderate",
        "MA crossover direction, sized to a target volatility.",
        "Shrinks exposure automatically when volatility rises.",
        tags={"volatility", "risk", "drawdown", "trend", "dynamic"},
    ),
    StrategyCard(
        "funding_arb", "Perp Funding Rate Arbitrage", "Carry", "8 hours", ["BTC", "ETH"],
        "Low",
        "Long spot / short perp when average funding is positive (reverse when negative).",
        "Unwinds when funding returns near zero.",
        check_ins="low", tags={"funding", "arbitrage", "carry", "neutral", "perp"},
    ),
    StrategyCard(
        "risk_off", "Stay in Cash", "Risk-off", "—", ["any"], "Low",
        "No entries.", "Closes nothing new; use with Stop to flatten.",
        check_ins="low", tags={"uncertain", "cash", "derisk", "de-risk", "hedge"},
    ),
]

BY_KEY = {c.key: c for c in CATALOG}


def list_cards(style: str | None = None, market: str | None = None) -> pd.DataFrame:
    rows = [
        {
            "key": c.key, "title": c.title, "style": c.style, "timeframe": c.timeframe,
            "markets": ",".join(c.markets), "risk": c.risk, "long_only": c.long_only,
            "check_ins": c.check_ins,
        }
        for c in CATALOG
        if (style is None or c.style.lower() == style.lower())
        and (market is None or market.upper() in c.markets or "any" in c.markets)
    ]
    return pd.DataFrame(rows)


def compare(keys: list[str], df: pd.DataFrame, config: BacktestConfig | None = None) -> pd.DataFrame:
    """Compare rules, trade frequency, and drawdown side by side."""
    rows = []
    for k in keys:
        card = BY_KEY[k]
        if card.key == "funding_arb" and "funding_rate" not in df:
            continue
        r = run_backtest(df, card.build(), config)
        rows.append(
            {
                "strategy": card.title, "style": card.style, "risk": card.risk,
                "ann_return": r.metrics["annual_return"], "sharpe": r.metrics["sharpe"],
                "max_drawdown": r.metrics["max_drawdown"],
                "trades_per_day": r.metrics["trades_per_day"],
            }
        )
    return pd.DataFrame(rows)


def match(text: str, top: int = 3) -> list[dict]:
    """Describe your style in plain language; get matching strategies with reasons."""
    words = set(re.findall(r"[a-z\-]+", text.lower()))
    wants_short = bool(words & {"short", "shorts", "shorting"})
    few_checkins = bool(words & {"busy", "fewer", "few", "can't", "cannot", "overnight"}) or (
        "all day" in text.lower()
    )
    daily = "daily" in words
    scored = []
    for c in CATALOG:
        if c.key == "risk_off":
            continue
        s = len(words & c.tags)
        s += sum(m.lower() in words for m in c.markets)
        if few_checkins and c.check_ins == "low":
            s += 2
        if wants_short and c.long_only:
            s -= 3
        if daily and c.timeframe == "1 day":
            s += 2
        if s > 0:
            scored.append((s, c))
    scored.sort(key=lambda x: -x[0])
    return [
        {
            "key": c.key, "title": c.title, "score": s, "risk": c.risk,
            "entries": c.entries, "exits": c.exits, "long_only": c.long_only,
            "check_ins": c.check_ins,
        }
        for s, c in scored[:top]
    ]
