"""Backtest: stress-test a strategy against fees and slippage."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .strategies import Strategy


@dataclass
class BacktestConfig:
    initial_capital: float = 10_000.0
    maker_bps: float = 10.0  # fee when providing liquidity (10 bps = 0.10%)
    taker_bps: float = 10.0  # fee when taking liquidity
    maker_ratio: float = 0.0  # share of volume filled as maker (0 = all market orders)
    fee_bps: float | None = None  # flat override of the maker/taker blend
    slippage_bps: float = 2.0  # per side
    periods_per_year: float | None = None  # inferred from index if None
    quote: str = "USDT"

    @property
    def effective_fee_bps(self) -> float:
        if self.fee_bps is not None:
            return self.fee_bps
        return self.maker_ratio * self.maker_bps + (1 - self.maker_ratio) * self.taker_bps


@dataclass
class BacktestResult:
    equity: pd.Series
    position: pd.Series
    returns: pd.Series
    trades: int
    metrics: dict
    config: BacktestConfig | None = None

    def summary(self) -> str:
        m = self.metrics
        q = self.config.quote if self.config else "USDT"
        return (
            f"Total return     {m['total_return']:>12.2%}\n"
            f"Annual return    {m['annual_return']:>12.2%}\n"
            f"Total P&L        {m['total_pnl']:>+12.2f} {q}\n"
            f"Max drawdown     {m['max_drawdown']:>12.2%}\n"
            f"Sharpe ratio     {m['sharpe']:>12.2f}\n"
            f"Win rate (bars)  {m['win_rate']:>12.2%}\n"
            f"Trades           {self.trades:>12d}\n"
            f"Fees + slippage  {m['cost_paid']:>12.2f} {q}\n"
            f"Final equity     {m['final_equity']:>12.2f} {q}"
        )

    def workbench(self, title: str = "") -> str:
        """Report in the same shape as a backtest workbench card."""
        m, c = self.metrics, self.config or BacktestConfig()
        idx = self.equity.index
        span = f"{idx[0]:%b %d} – {idx[-1]:%b %d, %Y}" if len(idx) else ""
        days = (idx[-1] - idx[0]).days if len(idx) > 1 else 0
        lines = [
            f"{days}-day workbench backtest",
            f"{span} · {title}".rstrip(" ·"),
            f"Annualized return  {m['annual_return']:.2%}    Total P&L  {m['total_pnl']:+.2f} {c.quote}",
            f"Max drawdown       {m['max_drawdown']:.2%}    Sharpe ratio  {m['sharpe']:.2f}",
            f"Fees · {c.maker_bps:g} bps maker / {c.taker_bps:g} bps taker"
            f" · slippage {c.slippage_bps:g} bps",
        ]
        if days and days < 365:
            lines.append(
                "Note: annualized figures extrapolate a short window and do not guarantee"
                " future performance."
            )
        return "\n".join(lines)


def _periods_per_year(index: pd.DatetimeIndex) -> float:
    if len(index) < 2:
        return 365.0
    step = pd.Series(index).diff().median().total_seconds()
    return (365 * 24 * 3600) / step  # crypto trades 24/7


def run_backtest(
    df: pd.DataFrame, strategy: Strategy, config: BacktestConfig | None = None
) -> BacktestResult:
    cfg = config or BacktestConfig()
    target = strategy.signal(df)
    # Decide on bar t close, hold during bar t+1 -> no look-ahead.
    pos = target.shift(1).fillna(0.0)
    if getattr(strategy, "return_source", "price") == "funding":
        asset_ret = df["funding_rate"].fillna(0.0)  # delta-neutral carry earns funding only
    else:
        asset_ret = df["close"].pct_change().fillna(0.0)

    turnover = pos.diff().abs().fillna(pos.abs()) * getattr(strategy, "legs", 1)
    cost_rate = (cfg.effective_fee_bps + cfg.slippage_bps) / 10_000
    costs = turnover * cost_rate

    strat_ret = pos * asset_ret - costs
    equity = cfg.initial_capital * (1 + strat_ret).cumprod()
    cost_paid = float((costs * equity.shift(1).fillna(cfg.initial_capital)).sum())

    ppy = cfg.periods_per_year or _periods_per_year(df.index)
    n = len(strat_ret)
    total = equity.iloc[-1] / cfg.initial_capital - 1
    annual = (1 + total) ** (ppy / max(n, 1)) - 1 if total > -1 else -1.0
    std = strat_ret.std()
    sharpe = float(strat_ret.mean() / std * np.sqrt(ppy)) if std > 0 else 0.0
    dd = equity / equity.cummax() - 1
    active = strat_ret[pos != 0]
    trades = int((pos.diff().fillna(pos) != 0).sum())

    metrics = {
        "total_return": float(total),
        "annual_return": float(annual),
        "max_drawdown": float(-dd.min()),
        "sharpe": sharpe,
        "win_rate": float((active > 0).mean()) if len(active) else 0.0,
        "cost_paid": cost_paid,
        "final_equity": float(equity.iloc[-1]),
        "total_pnl": float(equity.iloc[-1] - cfg.initial_capital),
        "exposure": float((pos != 0).mean()),
        "trades_per_day": trades / max((df.index[-1] - df.index[0]).total_seconds() / 86400, 1e-9)
        if len(df) > 1
        else 0.0,
    }
    return BacktestResult(equity, pos, strat_ret, trades, metrics, cfg)


def grid_search(
    df: pd.DataFrame,
    strategy_factory,
    grid: dict[str, list],
    config: BacktestConfig | None = None,
    objective: str = "sharpe",
) -> pd.DataFrame:
    """Refine: try parameter combinations and rank them by an objective metric."""
    import itertools

    keys = list(grid)
    rows = []
    for combo in itertools.product(*(grid[k] for k in keys)):
        params = dict(zip(keys, combo))
        res = run_backtest(df, strategy_factory(**params), config)
        rows.append({**params, **res.metrics, "trades": res.trades})
    return pd.DataFrame(rows).sort_values(objective, ascending=False).reset_index(drop=True)


def walk_forward(
    df: pd.DataFrame,
    strategy_factory,
    grid: dict[str, list],
    train: int = 600,
    test: int = 200,
    config: BacktestConfig | None = None,
    objective: str = "sharpe",
) -> pd.DataFrame:
    """Refine without fooling yourself: pick params in-sample, score them out-of-sample.

    Rolls a (train, test) window across the data. Each test window is scored with
    the best in-sample params; the gap between IS and OOS Sharpe estimates overfit.
    """
    rows = []
    for start in range(0, len(df) - train - test + 1, test):
        is_df = df.iloc[start : start + train]
        # give the OOS window the train tail as indicator warm-up, then score only the test part
        oos_df = df.iloc[start : start + train + test]
        best = grid_search(is_df, strategy_factory, grid, config, objective).iloc[0]
        params = {k: best[k] for k in grid}
        params = {k: (int(v) if float(v).is_integer() else float(v)) for k, v in params.items()}
        full = run_backtest(oos_df, strategy_factory(**params), config)
        oos_ret = full.returns.iloc[train:]
        ppy = (config.periods_per_year if config and config.periods_per_year else None) or _periods_per_year(df.index)
        std = oos_ret.std()
        rows.append(
            {
                "window_start": df.index[start + train],
                **params,
                "is_sharpe": float(best[objective]),
                "oos_sharpe": float(oos_ret.mean() / std * np.sqrt(ppy)) if std > 0 else 0.0,
                "oos_return": float((1 + oos_ret).prod() - 1),
            }
        )
    return pd.DataFrame(rows)


def reduce_drawdown(
    df: pd.DataFrame,
    strategy_factory,
    grid: dict[str, list],
    base_params: dict | None = None,
    keep_upside: float = 0.8,
    config: BacktestConfig | None = None,
) -> dict:
    """"Cut max drawdown without killing upside."

    Among the grid, pick the params with the lowest max drawdown whose total return
    keeps at least `keep_upside` of the baseline's (when the baseline is profitable).
    """
    base = run_backtest(df, strategy_factory(**(base_params or {})), config)
    table = grid_search(df, strategy_factory, grid, config, objective="sharpe")
    floor = keep_upside * base.metrics["total_return"] if base.metrics["total_return"] > 0 else -np.inf
    ok = table[table["total_return"] >= floor]
    if ok.empty:
        return {"improved": False, "baseline": base.metrics, "params": base_params or {}}
    best = ok.sort_values("max_drawdown").iloc[0]
    params = {k: (int(best[k]) if float(best[k]).is_integer() else float(best[k])) for k in grid}
    return {
        "improved": bool(best["max_drawdown"] < base.metrics["max_drawdown"]),
        "params": params,
        "baseline": {k: base.metrics[k] for k in ("total_return", "max_drawdown", "sharpe")},
        "candidate": {k: float(best[k]) for k in ("total_return", "max_drawdown", "sharpe")},
    }
