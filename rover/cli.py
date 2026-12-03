"""rover — from trading thesis to live execution (paper).

  python -m rover regime                         detect regime, suggest playbook
  python -m rover market [--style S] [--market M] list strategy marketplace
  python -m rover match "I trade BTC trends..."  match strategies to your style
  python -m rover compare ma_cross breakout ...  compare rules, frequency, drawdown
  python -m rover backtest --strategy NAME       cost-aware backtest (workbench card)
  python -m rover optimize --strategy NAME       parameter grid search
  python -m rover walkforward --strategy NAME    in-sample vs out-of-sample
  python -m rover improve --strategy NAME        cut drawdown without killing upside
  python -m rover paper --strategy NAME          paper trading monitor (replay)
  python -m rover ask "plain language request"   talk to it like a quant desk
  python -m rover check --exchange binance ...   deployment / API key safety check
"""

from __future__ import annotations

import argparse
import json

from . import marketplace
from .assistant import GRIDS, ask
from .backtest import BacktestConfig, grid_search, reduce_drawdown, run_backtest, walk_forward
from .data import add_synthetic_funding, load_csv, load_funding_csv, synthetic_ohlcv
from .paper import PaperTrader, replay
from .regime import PLAYBOOK, detect_regime
from .security import KeyPermissions, deployment_checklist
from .strategies import STRATEGIES, get_strategy


def _data(args):
    df = load_csv(args.csv) if args.csv else synthetic_ohlcv(n=args.bars, seed=args.seed)
    if args.funding_csv:
        df = load_funding_csv(df, args.funding_csv)
    elif not args.csv:
        df = add_synthetic_funding(df, seed=args.seed)
    return df


def _params(pairs: list[str] | None) -> dict:
    out = {}
    for p in pairs or []:
        k, v = p.split("=", 1)
        out[k] = float(v) if "." in v else int(v)
    return out


def _fmt(x):
    return f"{x:.4f}"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="rover", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--csv", help="OHLCV CSV (default: synthetic data)")
    ap.add_argument("--funding-csv", help="funding history CSV: timestamp,funding_rate (per 8h)")
    ap.add_argument("--bars", type=int, default=2000)
    ap.add_argument("--seed", type=int, default=42)
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("regime")
    sp = sub.add_parser("market")
    sp.add_argument("--style")
    sp.add_argument("--market")
    sp = sub.add_parser("match")
    sp.add_argument("text")
    sp = sub.add_parser("compare")
    sp.add_argument("keys", nargs="+", choices=sorted(marketplace.BY_KEY))

    def strat_args(p):
        p.add_argument("--strategy", default="ma_cross", choices=sorted(STRATEGIES))
        p.add_argument("--long-only", action="store_true")
        p.add_argument("--maker-bps", type=float, default=10.0)
        p.add_argument("--taker-bps", type=float, default=10.0)
        p.add_argument("--maker-ratio", type=float, default=0.0)
        p.add_argument("--slippage-bps", type=float, default=2.0)
        p.add_argument("--param", action="append", help="strategy param, e.g. fast=10")

    for name in ("backtest", "optimize", "walkforward", "improve", "paper"):
        strat_args(sub.add_parser(name))
    sp = sub.add_parser("ask")
    sp.add_argument("prompt")
    strat_args(sp)
    sp = sub.add_parser("check")
    sp.add_argument("--exchange", default="binance")
    sp.add_argument("--target", default="local", choices=["local", "vps"])
    sp.add_argument("--mode", default="paper", choices=["paper", "live"])
    sp.add_argument("--withdraw-enabled", action="store_true")
    sp.add_argument("--no-trade", action="store_true")

    args = ap.parse_args(argv)

    if args.cmd == "market":
        print(marketplace.list_cards(args.style, args.market).to_string(index=False))
        return 0
    if args.cmd == "match":
        for p in marketplace.match(args.text):
            print(f"- {p['title']} [{p['risk']}, check-ins: {p['check_ins']}]")
            print(f"    entries: {p['entries']}\n    exits:   {p['exits']}")
        return 0
    if args.cmd == "check":
        perms = KeyPermissions(read=True, trade=not args.no_trade, withdraw=args.withdraw_enabled)
        print(json.dumps(deployment_checklist(args.exchange, args.target, args.mode, perms), indent=2))
        return 0

    df = _data(args)

    if args.cmd == "regime":
        regime = detect_regime(df)
        print(json.dumps({"regime": regime, **PLAYBOOK[regime]}, indent=2))
        return 0
    if args.cmd == "compare":
        print(marketplace.compare(args.keys, df).to_string(index=False, float_format=_fmt))
        return 0

    long_only = True if args.long_only else None
    strat = get_strategy(args.strategy, allow_short=None if long_only is None else False,
                         **_params(args.param))
    cfg = BacktestConfig(maker_bps=args.maker_bps, taker_bps=args.taker_bps,
                         maker_ratio=args.maker_ratio, slippage_bps=args.slippage_bps)
    factory = lambda **p: get_strategy(  # noqa: E731
        args.strategy, allow_short=None if long_only is None else False, **p)

    if args.cmd == "backtest":
        res = run_backtest(df, strat, cfg)
        print(res.workbench(f"{strat.name} {strat.params}"))
        print()
        print(res.summary())
    elif args.cmd == "optimize":
        table = grid_search(df, factory, GRIDS[args.strategy], cfg)
        cols = list(GRIDS[args.strategy]) + ["sharpe", "annual_return", "max_drawdown", "trades"]
        print(table[cols].head(10).to_string(float_format=_fmt))
    elif args.cmd == "walkforward":
        wf = walk_forward(df, factory, GRIDS[args.strategy], config=cfg)
        print(wf.to_string(index=False, float_format=lambda x: f"{x:.3f}"))
        print(
            f"\nmean IS Sharpe {wf['is_sharpe'].mean():.2f}  |  "
            f"mean OOS Sharpe {wf['oos_sharpe'].mean():.2f}  |  "
            f"compounded OOS return {(1 + wf['oos_return']).prod() - 1:.2%}"
        )
    elif args.cmd == "improve":
        print(json.dumps(reduce_drawdown(df, factory, GRIDS[args.strategy], config=cfg), indent=2))
    elif args.cmd == "paper":
        trader = PaperTrader(strat, fee_bps=cfg.effective_fee_bps, slippage_bps=args.slippage_bps)
        replay(trader, df.iloc[-500:], warmup=150)
        print("Run log (last 8):")
        for line in trader.log[-8:]:
            print("  " + line)
        print(json.dumps(trader.status(), indent=2))
        print("Controls: stop & close positions | stop (keep positions) | pause new orders")
    elif args.cmd == "ask":
        ans = ask(args.prompt, df, strategy=args.strategy, config=cfg)
        print(f"[{ans.intent}]\n{ans.text}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
