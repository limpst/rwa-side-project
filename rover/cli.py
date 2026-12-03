"""Command line: python -m rover {regime,backtest,optimize,paper} ..."""

from __future__ import annotations

import argparse
import json

from .backtest import BacktestConfig, grid_search, run_backtest, walk_forward
from .data import load_csv, synthetic_ohlcv
from .paper import PaperTrader, replay
from .regime import suggest_strategies
from .strategies import STRATEGIES, get_strategy

GRIDS = {
    "ma_cross": {"fast": [10, 20, 30], "slow": [50, 80, 120]},
    "breakout": {"entry": [20, 40, 60], "exit": [10, 20]},
    "mean_reversion": {"window": [20, 30, 50], "entry_z": [1.5, 2.0, 2.5]},
    "vol_target": {"target_vol": [0.005, 0.01, 0.02]},
}


def _data(args):
    return load_csv(args.csv) if args.csv else synthetic_ohlcv(n=args.bars, seed=args.seed)


def _params(pairs: list[str] | None) -> dict:
    out = {}
    for p in pairs or []:
        k, v = p.split("=", 1)
        out[k] = float(v) if "." in v else int(v)
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="rover", description=__doc__)
    ap.add_argument("--csv", help="OHLCV CSV (default: synthetic data)")
    ap.add_argument("--bars", type=int, default=2000)
    ap.add_argument("--seed", type=int, default=42)
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("regime", help="detect market regime and suggest strategies")

    for name in ("backtest", "optimize", "walkforward", "paper"):
        sp = sub.add_parser(name)
        sp.add_argument("--strategy", default="ma_cross", choices=sorted(STRATEGIES))
        sp.add_argument("--long-only", action="store_true")
        sp.add_argument("--fee-bps", type=float, default=10.0)
        sp.add_argument("--slippage-bps", type=float, default=2.0)
        sp.add_argument("--param", action="append", help="strategy param, e.g. fast=10")

    args = ap.parse_args(argv)
    df = _data(args)

    if args.cmd == "regime":
        regime, strats = suggest_strategies(df)
        print(json.dumps({"regime": regime, "suggested": strats}, indent=2))
        return 0

    strat = get_strategy(args.strategy, allow_short=not args.long_only, **_params(args.param))
    cfg = BacktestConfig(fee_bps=args.fee_bps, slippage_bps=args.slippage_bps)

    if args.cmd == "backtest":
        res = run_backtest(df, strat, cfg)
        print(f"{strat.name} {strat.params}  |  {df.index[0]:%Y-%m-%d} → {df.index[-1]:%Y-%m-%d}")
        print(res.summary())
    elif args.cmd == "optimize":
        factory = lambda **p: get_strategy(args.strategy, allow_short=not args.long_only, **p)  # noqa: E731
        table = grid_search(df, factory, GRIDS[args.strategy], cfg)
        cols = list(GRIDS[args.strategy]) + ["sharpe", "annual_return", "max_drawdown", "trades"]
        print(table[cols].head(10).to_string(float_format=lambda x: f"{x:.4f}"))
    elif args.cmd == "walkforward":
        factory = lambda **p: get_strategy(args.strategy, allow_short=not args.long_only, **p)  # noqa: E731
        wf = walk_forward(df, factory, GRIDS[args.strategy], config=cfg)
        print(wf.to_string(index=False, float_format=lambda x: f"{x:.3f}"))
        print(
            f"\nmean IS Sharpe {wf['is_sharpe'].mean():.2f}  |  "
            f"mean OOS Sharpe {wf['oos_sharpe'].mean():.2f}  |  "
            f"compounded OOS return {(1 + wf['oos_return']).prod() - 1:.2%}"
        )
    elif args.cmd == "paper":
        trader = PaperTrader(strat, fee_bps=args.fee_bps, slippage_bps=args.slippage_bps)
        replay(trader, df.iloc[-500:], warmup=150)
        for line in trader.log[-10:]:
            print(line)
        print(json.dumps(trader.status(), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
