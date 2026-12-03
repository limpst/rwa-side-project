import numpy as np
import pandas as pd
import pytest

from rover import BacktestConfig, get_strategy, run_backtest, synthetic_ohlcv
from rover.backtest import grid_search
from rover.paper import PaperTrader, State, replay
from rover.regime import detect_regime


@pytest.fixture(scope="module")
def df():
    return synthetic_ohlcv(n=1200, seed=7)


def test_synthetic_shape(df):
    assert list(df.columns) == ["open", "high", "low", "close", "volume"]
    assert (df["high"] >= df[["open", "close"]].max(axis=1)).all()
    assert (df["low"] <= df[["open", "close"]].min(axis=1)).all()


@pytest.mark.parametrize("name", ["ma_cross", "breakout", "mean_reversion", "vol_target"])
def test_signals_bounded(df, name):
    sig = get_strategy(name).signal(df)
    assert len(sig) == len(df)
    assert sig.between(-1, 1).all()


def test_long_only(df):
    sig = get_strategy("ma_cross", allow_short=False).signal(df)
    assert (sig >= 0).all()


def test_no_lookahead(df):
    """Changing a future bar must not change the position held before it."""
    strat = get_strategy("ma_cross")
    base = run_backtest(df, strat).position
    df2 = df.copy()
    df2.iloc[-1, df2.columns.get_loc("close")] *= 2
    assert base.iloc[:-1].equals(run_backtest(df2, strat).position.iloc[:-1])


def test_costs_reduce_returns(df):
    strat = get_strategy("ma_cross", fast=5, slow=20)
    free = run_backtest(df, strat, BacktestConfig(fee_bps=0, slippage_bps=0))
    costly = run_backtest(df, strat, BacktestConfig(fee_bps=10, slippage_bps=5))
    assert costly.metrics["final_equity"] < free.metrics["final_equity"]
    assert costly.metrics["cost_paid"] > 0


def test_flat_strategy_keeps_capital():
    df = synthetic_ohlcv(n=50, seed=1)
    strat = get_strategy("ma_cross", fast=100, slow=200)  # never warms up
    res = run_backtest(df, strat)
    assert res.metrics["final_equity"] == pytest.approx(10_000.0)
    assert res.trades == 0


def test_buy_and_hold_matches_price():
    df = synthetic_ohlcv(n=300, seed=3)

    class Hold:
        name = "hold"

        def signal(self, d):
            return pd.Series(1.0, index=d.index)

    res = run_backtest(df, Hold(), BacktestConfig(fee_bps=0, slippage_bps=0))
    expected = df["close"].iloc[-1] / df["close"].iloc[0]
    assert res.metrics["final_equity"] / 10_000 == pytest.approx(expected, rel=1e-9)


def test_grid_search_sorted(df):
    table = grid_search(
        df, lambda **p: get_strategy("ma_cross", **p), {"fast": [10, 20], "slow": [60, 90]}
    )
    assert len(table) == 4
    assert table["sharpe"].is_monotonic_decreasing


def test_walk_forward_windows(df):
    from rover.backtest import walk_forward

    wf = walk_forward(
        df, lambda **p: get_strategy("ma_cross", **p), {"fast": [10, 20], "slow": [60]},
        train=600, test=200,
    )
    assert len(wf) == 3  # starts at 0, 200, 400 for 1200 bars
    assert {"is_sharpe", "oos_sharpe", "oos_return"} <= set(wf.columns)


def test_regime_labels(df):
    assert detect_regime(df) in {"uptrend", "downtrend", "range", "high_volatility"}
    up = pd.DataFrame(
        {"close": np.exp(np.linspace(0, 1, 600)) * 100},
        index=pd.date_range("2026-01-01", periods=600, freq="h"),
    )
    assert detect_regime(up) == "uptrend"


def test_paper_trader_controls(df):
    trader = replay(PaperTrader(get_strategy("ma_cross")), df.iloc[:400], warmup=100)
    assert trader.fills, "expected some trades"
    eq_before = trader.equity
    trader.stop(close_positions=True)
    assert trader.qty == 0
    assert trader.state == State.STOPPED
    assert trader.equity <= eq_before + 1e-9  # closing costs fees, never adds money
    n = len(trader.fills)
    trader.on_bar(df.iloc[:450])
    assert len(trader.fills) == n  # stopped -> no new orders


def test_paper_pause_blocks_new_entries(df):
    trader = PaperTrader(get_strategy("ma_cross"))
    trader.pause_new_orders()
    replay(trader, df.iloc[:400], warmup=100)
    assert trader.qty == 0 and not trader.fills
