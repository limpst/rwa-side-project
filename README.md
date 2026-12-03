# rwa-side-project

> **From trading thesis to live execution.**
> AI-native quant infrastructure for global crypto traders — a hands-on reimplementation of the
> [AlgoRover](https://www.algorover.ai) workflow in a small Python package, `rover`.

**Ideas into rules. Rules into execution.** This project turns discretionary market insight into systematic,
testable trading rules, then backtests them with real friction, proves them in paper trading, and keeps them
running 24/7 — without giving up custody of funds or keys.

📄 [Technical report (KR)](docs/TECHNICAL_REPORT.md) · 🗺️ [PDF → code coverage map](docs/PDF_COVERAGE.md)

---

## Quick start

```bash
pip install -r requirements.txt
python -m pytest -q                      # 37 tests

python -m rover regime                   # what regime are we in, which playbook fits
python -m rover market                   # strategy marketplace
python -m rover match "I trade BTC trends and can't watch the market all day"
python -m rover compare two_profit_targets price_channel ma_trend
python -m rover backtest --strategy breakout --maker-bps 2 --taker-bps 5 --maker-ratio 0.5
python -m rover walkforward --strategy ma_cross
python -m rover improve --strategy ma_cross          # cut drawdown without killing upside
python -m rover paper --strategy price_channel       # paper trading monitor
python -m rover ask "Funding flipped negative. How should I adjust?"
python -m rover check --exchange binance --target vps --mode paper
```

Without `--csv` the tools use synthetic regime-switching OHLCV + funding data so everything runs offline.
Use your own data with `--csv bars.csv` (timestamp, open, high, low, close, volume) and
`--funding-csv funding.csv` (timestamp, funding_rate per 8h).

---

## Why: markets never rest. But you can.

- Step away, and you miss the breakout.
- Stay up late, and you chase the wick.
- Trade on emotion, and you break your plan.

**Automate the discipline. Reclaim your time.**

## Institutional quant edge, built for everyday traders

| Market intuition | → | Systematic rules |
|---|---|---|
| Watch the market · Read the market · Review past trades | `rover` | Entries and exits · Position sizing · Dynamic risk |

## Define. Backtest. Execute. Refine.

| Step | What it means | In this repo |
|---|---|---|
| **01 Define** | Codify your thesis into clear rules | `rover/strategies.py`, `rover/regime.py` |
| **02 Backtest** | Stress-test against fees and slippage | `rover/backtest.py` — next-bar execution, maker/taker fees, slippage |
| **03 Execute** | Validate in paper before going live | `rover/paper.py` — paper exchange, monitor, controls |
| **04 Refine** | Track fills and adapt as regimes shift | `grid_search`, `walk_forward`, `reduce_drawdown`, `regime_timeline` |

## A strategy research network

Find new strategies → validate them → keep them up to date. Traders can explore the research and verify
the results for themselves: every card in the marketplace can be re-backtested, compared, tuned and
walk-forward tested locally.

## Every market regime, matched with the right playbook

| What you observe | Playbook | Strategies |
|---|---|---|
| Uptrend / downtrend | Trend following and breakouts | `ma_cross`, `breakout`, `two_profit_targets`, `price_channel`, `ma_trend` |
| Range-bound | Mean reversion and range trading | `mean_reversion` |
| High volatility, wider swings | Volatility & dynamic risk controls | `vol_target` |
| Funding rate shifts | Perp funding rate arbitrage | `funding_arb` |
| Uncertain markets | De-risk, hedge, or stay in cash | `risk_off` |

## Strategy marketplace

Inspect, test, and deploy. Each card lists market, style, timeframe, risk label, and its entry/exit rules.

| Strategy | Style | Timeframe | Risk | Notes |
|---|---|---|---|---|
| BTC Trend and Two Profit Targets | Momentum | 1h | Moderate | Long only, two take-profits, few check-ins |
| Price Channel | Breakout | 1d | Regime specific | Daily signals, long and short |
| Moving Average Trend | Momentum | 1d | Regime specific | Daily signals, long and short |
| Moving Average Crossover | Momentum | 1h | Moderate | Classic trend following |
| Volume-Confirmed Breakout | Breakout | 1h | High risk | Breakout only with higher volume |
| Z-Score Range Fade | Mean reversion | 3m–1h | High risk | Range markets |
| Volatility-Targeted Trend | Momentum | 1h | Moderate | Dynamic risk sizing |
| Perp Funding Rate Arbitrage | Carry | 8h | Low | Delta-neutral spot vs perp |
| Stay in Cash | Risk-off | — | Low | Uncertain markets |

**Describe your style, get a match:**

```text
$ python -m rover match "I trade BTC trends and can't watch the market all day"
- BTC Trend and Two Profit Targets [Moderate, check-ins: low]
- Price Channel [Regime specific, check-ins: low]
- Moving Average Trend [Regime specific, check-ins: low]
```

## Skip the complex terminals — trade in plain language

`python -m rover ask "..."` routes a plain-language request to one of six capabilities:

1. Explore and compare strategies — *"BTC is ranging. What setups fit?"*
2. Define trading rules — *"Enter only on a breakout with higher volume."*
3. Backtest and analyze — *"How did this setup hold up over the last year?"*
4. Look for improvements — *"Cut max drawdown without killing upside."*
5. Help deploy automated trading — *"Run this in paper so I can step away overnight."*
6. Find and test new strategies — *"Funding flipped negative. How should I adjust?"*

Inside an AI agent you already use (Codex, Claude Code, Cursor, WorkBuddy preview), the agent handles the
language and calls these same CLI commands: **enable** → **connect exchange / paper** → **prompt & run**.
Live trading starts only after you approve it.

## Backtest with real friction

```text
$ python -m rover ask "Show me the 90-day BTC/USDT backtest. Include trading fees, return, and drawdown."
83-day workbench backtest
Jan 01 – Mar 25, 2026 · ma_cross
Annualized return  641.01%    Total P&L  +5797.58 USDT
Max drawdown       48.19%    Sharpe ratio  2.83
Fees · 10 bps maker / 10 bps taker · slippage 2 bps
Note: annualized figures extrapolate a short window and do not guarantee future performance.
```

(Synthetic data — shown to illustrate the report format, not a performance claim.)

## Prove it in paper. Scale it live.

1. Connect a supported exchange; set position size and risk settings.
2. Run the strategy in a paper account and check how it executes orders.
3. You decide if and when to go live.

The paper monitor shows exchange · Demo, reconciliation status, strategy version, deployed/updated time,
realized and unrealized P&L, open positions, desired state, and the run log. Controls:
**Stop and close positions** · **Stop (keep positions)** · **Pause new orders**.
If the trader's position and the account disagree, it pauses new orders automatically.

Run it on your computer or your own VPS — keep the device and its exchange connection online.

## Your funds. Your keys. Your execution.

| | |
|---|---|
| **Non-custodial** | Funds stay in your exchange account |
| **Local API key storage** | Keys come from environment variables on the machine running the strategy (`BINANCE_API_KEY`, …); never committed |
| **Least privilege** | Read + trade only, **withdrawals disabled** — `rover check` refuses keys with withdraw permission |
| **Emergency stop** | Monitor orders/positions; stop execution or explicitly close positions |

**Supported ecosystem** — Exchanges: Binance, OKX, Bybit, Bitget, Gate.io · AI agents: Codex, Claude Code,
Cursor, WorkBuddy (preview). Exchange, account, instrument, and mode availability can vary.

## Project layout

```
rover/
├── data.py         OHLCV/funding loaders, synthetic data
├── strategies.py   9 strategies (Define)
├── regime.py       6-regime detection + playbook
├── backtest.py     costs, metrics, workbench report, grid search, walk-forward, reduce_drawdown
├── marketplace.py  strategy cards, compare, style matching
├── assistant.py    plain-language intents (6 capabilities)
├── paper.py        paper exchange, trader, monitor, reconcile, controls
├── security.py     key loading, permission checks, deployment checklist
└── cli.py          python -m rover ...
docs/TECHNICAL_REPORT.md   overview, motivation, glossary, algorithms, references (Korean)
docs/PDF_COVERAGE.md       page-by-page mapping of the brand overview to this code
```

## About AlgoRover (source material)

AlgoRover is based in the United States with offices in Hong Kong and Singapore, combining AI, quantitative
finance, and software engineering. Team specialties: artificial intelligence, quantitative finance, software
engineering, fintech; team members studied at NYU, UC Berkeley, Tsinghua University and Peking University.

- Website: https://www.algorover.ai — *Start Building* · *Request a demo*
- Contact: agent_strategy@algorover.ai · X [@AlgoRoverQuant](https://x.com/AlgoRoverQuant) · Telegram (English)

## Disclaimer

This is a personal research/learning project built from public brand material; it is not affiliated with or
endorsed by AlgoRover. It provides software and research tools, **not financial advice**. Digital asset
derivatives trading involves substantial risk of loss.
