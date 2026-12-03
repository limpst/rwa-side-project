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


# ---- PDF coverage: new features -------------------------------------------------
from rover import marketplace  # noqa: E402
from rover.assistant import CAPABILITIES, ask  # noqa: E402
from rover.data import add_synthetic_funding  # noqa: E402
from rover.regime import PLAYBOOK  # noqa: E402
from rover.security import (  # noqa: E402
    SUPPORTED_AGENTS, SUPPORTED_EXCHANGES, ApiCredentials, KeyPermissions,
    check_permissions, deployment_checklist,
)


@pytest.fixture(scope="module")
def fdf(df):
    return add_synthetic_funding(df, seed=1)


@pytest.mark.parametrize("name", ["ma_trend", "price_channel", "two_profit_targets", "risk_off"])
def test_new_strategies_bounded(df, name):
    sig = get_strategy(name).signal(df)
    assert sig.between(-1, 1).all()


def test_two_profit_targets_long_only_and_scales_out(df):
    sig = get_strategy("two_profit_targets").signal(df)
    assert (sig >= 0).all()
    assert set(sig.unique()) <= {0.0, 0.5, 1.0}


def test_risk_off_stays_in_cash(df):
    res = run_backtest(df, get_strategy("risk_off"))
    assert res.metrics["final_equity"] == pytest.approx(10_000.0)


def test_funding_arb_earns_funding_not_price(fdf):
    strat = get_strategy("funding_arb")
    free = run_backtest(fdf, strat, BacktestConfig(fee_bps=0, slippage_bps=0))
    pos = free.position
    expected = (pos * fdf["funding_rate"]).add(1).prod() * 10_000
    assert free.metrics["final_equity"] == pytest.approx(expected)
    with pytest.raises(ValueError):
        strat.signal(df=fdf.drop(columns="funding_rate"))


def test_maker_taker_blend():
    cfg = BacktestConfig(maker_bps=2, taker_bps=10, maker_ratio=0.5)
    assert cfg.effective_fee_bps == 6
    assert BacktestConfig(fee_bps=3).effective_fee_bps == 3


def test_workbench_report(df):
    txt = run_backtest(df, get_strategy("ma_cross")).workbench("BTC/USDT")
    assert "workbench backtest" in txt and "bps maker" in txt and "do not guarantee" in txt


def test_playbook_covers_all_regimes():
    assert set(PLAYBOOK) == {
        "uptrend", "downtrend", "range", "high_volatility", "funding_shift", "uncertain"
    }
    for v in PLAYBOOK.values():
        for s in v["strategies"]:
            get_strategy(s)


def test_marketplace_match_btc_trend_busy():
    picks = marketplace.match("I trade BTC trends and can't watch the market all day.")
    assert picks[0]["key"] == "two_profit_targets"
    short = marketplace.match("daily signals with the option to go short")
    assert {p["key"] for p in short} >= {"price_channel", "ma_trend"}


def test_marketplace_compare(df):
    t = marketplace.compare(["ma_cross", "breakout"], df)
    assert {"ann_return", "sharpe", "max_drawdown", "trades_per_day"} <= set(t.columns)


@pytest.mark.parametrize(
    "prompt,intent",
    [
        ("BTC is ranging. What setups fit?", "explore"),
        ("Enter only on a breakout with higher volume.", "define_rules"),
        ("How did this setup hold up over the last year?", "backtest"),
        ("Show me the 90-day BTC/USDT backtest. Include trading fees, return, and drawdown.", "backtest"),
        ("Cut max drawdown without killing upside.", "improve"),
        ("Run this in paper so I can step away overnight.", "deploy_paper"),
        ("Funding flipped negative. How should I adjust?", "funding_adjust"),
    ],
)
def test_plain_language_prompts(fdf, prompt, intent):
    assert ask(prompt, fdf).intent == intent
    assert len(CAPABILITIES) == 6


def test_live_requires_approval():
    with pytest.raises(PermissionError):
        PaperTrader(get_strategy("ma_cross"), mode="live")


def test_paper_reconcile_and_pnl(df):
    trader = replay(PaperTrader(get_strategy("price_channel")), df.iloc[:500], warmup=100)
    s = trader.status()
    assert s["reconciled"] == "OK" and s["exchange"].endswith("Demo")
    assert s["equity"] == pytest.approx(10_000 + trader.realized_pnl + trader.unrealized_pnl, abs=0.05)
    trader.exchange.position += 0.5  # simulate a drift between trader and account
    assert trader.reconcile()["ok"] is False
    assert trader.state == State.PAUSED


def test_security_rules():
    assert check_permissions(KeyPermissions(True, True, False)) == []
    assert check_permissions(KeyPermissions(True, True, True))
    chk = deployment_checklist("binance", "vps", "paper", KeyPermissions(True, True, False))
    assert chk["ok"]
    assert "secret" not in repr(ApiCredentials("binance", "abcdefgh123", "secret"))
    assert set(SUPPORTED_EXCHANGES) == {"binance", "okx", "bybit", "bitget", "gateio"}
    assert "Claude Code" in SUPPORTED_AGENTS
