"""Trade in plain language — a rule-based stand-in for "talk to AI like a quant desk".

Six things it can do:
  1. Explore and compare strategies
  2. Define trading rules
  3. Backtest and analyze
  4. Look for improvements
  5. Help deploy automated trading (paper first)
  6. Find and test new strategies

The intent parser is deliberately simple (keywords → action). Inside an AI agent
(Codex, Claude Code, Cursor, …) the agent does the language understanding and calls
these same functions.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from . import marketplace
from .backtest import BacktestConfig, grid_search, reduce_drawdown, run_backtest
from .paper import PaperTrader, replay
from .regime import PLAYBOOK, detect_regime
from .strategies import get_strategy

CAPABILITIES = [
    "Explore and compare strategies",
    "Define trading rules",
    "Backtest and analyze",
    "Look for improvements",
    "Help deploy automated trading",
    "Find and test new strategies",
]

GRIDS = {
    "ma_cross": {"fast": [10, 20, 30], "slow": [50, 80, 120]},
    "ma_trend": {"window": [20, 50, 100]},
    "breakout": {"entry": [20, 40, 60], "exit": [10, 20]},
    "price_channel": {"entry": [10, 20, 40], "exit": [5, 10]},
    "two_profit_targets": {"tp1": [0.02, 0.03], "tp2": [0.05, 0.08], "stop": [0.02, 0.04]},
    "mean_reversion": {"window": [20, 30, 50], "entry_z": [1.5, 2.0, 2.5]},
    "vol_target": {"target_vol": [0.005, 0.01, 0.02]},
    "funding_arb": {"window": [8, 24, 72], "threshold": [0.00001, 0.00002, 0.00005]},
}


@dataclass
class Answer:
    intent: str
    text: str
    data: object = None


def _has(t: str, *keys: str) -> bool:
    return any(k in t for k in keys)


def ask(prompt: str, df: pd.DataFrame, strategy: str = "ma_cross",
        config: BacktestConfig | None = None) -> Answer:
    t = prompt.lower()
    cfg = config or BacktestConfig()

    # 6. funding regime question
    if _has(t, "funding"):
        f = df["funding_rate"].iloc[-24:].mean() if "funding_rate" in df else None
        side = (
            "negative → shorts pay longs; reverse the carry (short spot / long perp) "
            "or unwind and reduce long exposure"
            if f is not None and f < 0
            else "positive → longs pay shorts; long spot / short perp collects it"
        )
        res = run_backtest(df, get_strategy("funding_arb"), cfg) if f is not None else None
        txt = f"Funding is {side}. Playbook: {PLAYBOOK['funding_shift']['approach']}."
        if res:
            txt += f"\nfunding_arb backtest:\n{res.summary()}"
        return Answer("funding_adjust", txt, res)

    # 1. "BTC is ranging. What setups fit?" / regime questions
    if _has(t, "ranging", "range", "what setups", "which setups", "regime", "market now"):
        regime = "range" if _has(t, "ranging", "range") else detect_regime(df)
        pb = PLAYBOOK[regime]
        table = marketplace.compare(pb["strategies"], df, cfg)
        return Answer(
            "explore", f"Regime: {regime} → {pb['approach']}\n{table.to_string(index=False)}", table
        )

    # 2. "Enter only on a breakout with higher volume."
    if _has(t, "breakout") and _has(t, "volume"):
        strat = get_strategy("breakout", volume_mult=1.5)
        res = run_backtest(df, strat, cfg)
        return Answer(
            "define_rules",
            "Rule defined: enter on a 40-bar high/low break only when volume ≥ 1.5× its "
            f"40-bar average; exit on the opposite 20-bar channel.\n{res.summary()}",
            res,
        )

    # 4. "Cut max drawdown without killing upside."
    if _has(t, "cut", "reduce", "lower", "improve", "better") and not _has(t, "backtest"):
        out = reduce_drawdown(df, lambda **p: get_strategy(strategy, **p), GRIDS[strategy], config=cfg)
        return Answer("improve", f"{strategy}: {out}", out)

    # 5. "Run this in paper so I can step away overnight."
    if _has(t, "paper", "deploy", "overnight", "run this"):
        trader = replay(PaperTrader(get_strategy(strategy)), df.iloc[-500:], warmup=150)
        return Answer(
            "deploy_paper",
            "Running in paper (demo) mode. Live trading starts only after you approve it.\n"
            + "\n".join(f"{k}: {v}" for k, v in trader.status().items()),
            trader,
        )

    # 6. find and test new strategies
    if _has(t, "new strateg", "find", "search"):
        table = grid_search(df, lambda **p: get_strategy(strategy, **p), GRIDS[strategy], cfg)
        return Answer("find_new", table.head(5).to_string(index=False), table)

    # 3. "How did this setup hold up over the last year?" / backtest
    if _has(t, "backtest", "hold up", "how did", "perform", "last year", "90-day", "90 day"):
        days = 365 if "year" in t else 90 if "90" in t else None
        sub = df[df.index >= df.index[-1] - pd.Timedelta(days=days)] if days else df
        res = run_backtest(sub, get_strategy(strategy), cfg)
        return Answer("backtest", res.workbench(strategy), res)

    # 1. style description → marketplace match
    picks = marketplace.match(prompt)
    if picks:
        lines = [
            f"- {p['title']} ({p['risk']}): {p['entries']} {p['exits']}" for p in picks
        ]
        return Answer("match", "Strategies that fit:\n" + "\n".join(lines), picks)

    return Answer("help", "I can: " + "; ".join(CAPABILITIES))
