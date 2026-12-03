# rwa-side-project

> **From trading thesis to live execution.**
> AI-native quant infrastructure for global crypto traders, built on [AlgoRover](https://www.algorover.ai).

This project turns discretionary market insight into systematic, testable trading rules — then backtests, paper-trades, and runs them 24/7 without giving up custody of funds or keys.

---

## Overview

| | |
|---|---|
| **Goal** | Convert market intuition (watching, reading, reviewing trades) into systematic rules: entries/exits, position sizing, dynamic risk |
| **Markets** | Crypto spot & perpetuals |
| **Interface** | Plain-language prompts through AI coding agents (Codex, Claude Code, Cursor, WorkBuddy preview) |
| **Custody** | Non-custodial — funds stay on the exchange, API keys stay on the machine running the strategy |

## Workflow

```
 01 Define  ──▶  02 Backtest  ──▶  03 Execute  ──▶  04 Refine
    │               │                 │                 │
 Codify the      Stress-test       Validate in       Track fills and
 thesis into     against fees      paper before      adapt as market
 clear rules     and slippage      going live        regimes shift
```

## Strategy playbook by market regime

| Regime | Approach |
|---|---|
| Trending (up / down) | Trend following, breakouts |
| Range-bound | Mean reversion, range trading |
| High volatility | Volatility filters, dynamic risk controls |
| Funding-rate shifts | Perp funding-rate arbitrage |
| Uncertain | De-risk, hedge, or stay in cash |

## Getting started

1. **Enable the plugin** — install and enable the AlgoRover Live plugin in your AI workspace.
2. **Connect an exchange (paper first)** — pick a supported exchange and connect its demo account.
3. **Prompt & run** — describe the strategy, review the generated setup, and approve when it should run.

Live trading starts only after explicit approval.

### Example prompts

```text
BTC is ranging. What setups fit?
Enter only on a breakout with higher volume.
Show me the 90-day BTC/USDT backtest. Include trading fees, return, and drawdown.
Cut max drawdown without killing upside.
Run this in paper so I can step away overnight.
Funding flipped negative. How should I adjust?
```

## Backtesting

- Include realistic friction: maker/taker fees (e.g. 10 bps / 10 bps) and slippage.
- Track annualized return, total P&L, max drawdown, and Sharpe ratio.
- Iterate: ask the AI about results, adjust parameters/rules/risk, and re-run.

> Short-window (e.g. 90-day) annualized figures are extrapolations and do not guarantee future performance.

## Deployment

Run on a **local machine** or a **self-hosted VPS**. The device and its exchange connection must stay online.

Trading monitor controls:

- **Stop and close positions**
- **Stop (keep positions)**
- **Pause new orders**
- **Run log** — orders, fills, positions, reconciliation status

## Supported ecosystem

| Exchanges | AI agents |
|---|---|
| Binance, OKX, Bybit, Bitget, Gate.io | Codex, Claude Code, Cursor, WorkBuddy (preview) |

Exchange, account, instrument, and mode availability can vary.

## Security

- **Non-custodial** — funds remain in your exchange account.
- **Local API key storage** — keys stay on your computer or VPS.
- **Least privilege** — grant read + trade permissions only; **disable withdrawals**.
- **Emergency stop** — monitor orders and positions in real time; stop execution or explicitly confirm closing positions.
- Never commit API keys or `.env` files to this repository.

## Links

- Website: https://www.algorover.ai
- Contact: agent_strategy@algorover.ai
- X: [@AlgoRoverQuant](https://x.com/AlgoRoverQuant)

## Disclaimer

This project uses trading software and research tools; it is **not financial advice**. Digital asset derivatives trading involves substantial risk of loss.
