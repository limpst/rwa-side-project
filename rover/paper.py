"""Execute: prove it in paper, then decide if and when to go live.

The trader runs 24/7 on your own machine or VPS:
  - Monitor and execute: watch for signals, place orders by your rules
  - Review and stop: see orders, fills, positions; stop whenever you need to
Controls mirror a trading monitor:
  - stop(close_positions=True)   -> "Stop and close positions"
  - stop(close_positions=False)  -> "Stop (keep positions)"
  - pause_new_orders()           -> "Pause new orders" (exits still allowed)
  - run log                      -> trader.log
Funds stay in the (paper) exchange account; the trader only sends orders to it and
reconciles its own view against the account. Live mode is refused unless explicitly
approved — and is not implemented in this MVP.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

import pandas as pd

from .strategies import Strategy


class State(str, Enum):
    RUNNING = "running"
    PAUSED = "paused_new_orders"
    STOPPED = "stopped"


@dataclass
class Fill:
    time: pd.Timestamp
    side: str
    qty: float
    price: float
    fee: float


@dataclass
class PaperExchange:
    """Stands in for an exchange demo account: it holds the funds and the position."""

    name: str = "BINANCE"
    cash: float = 10_000.0
    position: float = 0.0
    fee_bps: float = 10.0
    slippage_bps: float = 2.0

    def market_order(self, qty: float, price: float) -> tuple[float, float]:
        slip = self.slippage_bps / 10_000
        px = price * (1 + slip) if qty > 0 else price * (1 - slip)
        fee = abs(qty) * px * self.fee_bps / 10_000
        self.cash -= qty * px + fee
        self.position += qty
        return px, fee


@dataclass
class PaperTrader:
    strategy: Strategy
    symbol: str = "BTCUSDT"
    cash: float = 10_000.0
    fee_bps: float = 10.0
    slippage_bps: float = 2.0
    max_position_frac: float = 1.0  # position sizing: fraction of equity at |signal| = 1
    rebalance_band: float = 0.10  # resize only when off target by more than 10%
    mode: str = "paper"  # "paper" or "live"
    approved_live: bool = False
    version: str = "0.1.0"
    exchange: PaperExchange | None = None
    state: State = State.RUNNING
    qty: float = 0.0
    avg_price: float = 0.0
    realized_pnl: float = 0.0
    fills: list[Fill] = field(default_factory=list)
    log: list[str] = field(default_factory=list)
    deployed_at: pd.Timestamp | None = None
    updated_at: pd.Timestamp | None = None
    last_reconcile: dict = field(default_factory=dict)
    _last_price: float = 0.0

    def __post_init__(self) -> None:
        if self.mode == "live":
            if not self.approved_live:
                raise PermissionError("Live trading starts only after you approve it (approved_live=True).")
            raise NotImplementedError("Live exchange adapters are not part of this MVP; use paper mode.")
        if self.exchange is None:
            self.exchange = PaperExchange(
                cash=self.cash, fee_bps=self.fee_bps, slippage_bps=self.slippage_bps
            )

    # ---- controls -------------------------------------------------------
    def pause_new_orders(self) -> None:
        self.state = State.PAUSED
        self._log("paused new orders")

    def resume(self) -> None:
        self.state = State.RUNNING
        self._log("resumed")

    def stop(self, close_positions: bool = True, time: pd.Timestamp | None = None) -> None:
        if close_positions and self.qty != 0:
            self._fill(-self.qty, self._last_price, time)
        self.state = State.STOPPED
        self._log(f"stopped (close_positions={close_positions})", time)

    # ---- accounting -----------------------------------------------------
    @property
    def unrealized_pnl(self) -> float:
        return self.qty * (self._last_price - self.avg_price) if self.qty else 0.0

    @property
    def equity(self) -> float:
        return self.exchange.cash + self.exchange.position * self._last_price

    def reconcile(self, time=None) -> dict:
        """Compare the trader's expected position with the exchange account."""
        diff = abs(self.qty - self.exchange.position)
        self.last_reconcile = {"time": time or self.updated_at, "ok": diff < 1e-9, "diff": diff}
        if not self.last_reconcile["ok"]:
            self._log(f"RECONCILE MISMATCH diff={diff:.8f} — pausing new orders", time)
            self.state = State.PAUSED
        return self.last_reconcile

    def status(self) -> dict:
        return {
            "exchange": f"{self.exchange.name} · {'Demo' if self.mode == 'paper' else 'Live'}",
            "symbol": f"{self.symbol} Perp",
            "strategy": f"{self.strategy.name} {self.version}",
            "state": self.state.value,
            "desired": "running" if self.state != State.STOPPED else "stopped",
            "deployed_at": str(self.deployed_at),
            "updated_at": str(self.updated_at),
            "reconciled": "OK" if self.last_reconcile.get("ok", True) else "MISMATCH",
            "open_positions": int(self.qty != 0),
            "position_qty": round(self.qty, 6),
            "last_price": round(self._last_price, 2),
            "realized_pnl": round(self.realized_pnl, 2),
            "unrealized_pnl": round(self.unrealized_pnl, 2),
            "equity": round(self.equity, 2),
            "fills": len(self.fills),
        }

    # ---- execution ------------------------------------------------------
    def on_bar(self, history: pd.DataFrame) -> None:
        """Feed all bars up to and including the latest closed bar."""
        if self.state == State.STOPPED or len(history) == 0:
            return
        now = history.index[-1]
        if self.deployed_at is None:
            self.deployed_at = now
            self._log(f"deployed {self.strategy.name} {self.version} in {self.mode} mode", now)
        self.updated_at = now
        price = float(history["close"].iloc[-1])
        self._last_price = price
        target = float(self.strategy.signal(history).iloc[-1])
        target_qty = target * self.max_position_frac * self.equity / price
        delta = target_qty - self.qty

        if self.state == State.PAUSED:
            # only allow reducing exposure
            if target_qty * self.qty < 0:
                delta = -self.qty
            elif abs(target_qty) >= abs(self.qty):
                delta = 0.0
        flips = target_qty * self.qty <= 0  # open, close, or reverse
        drift = abs(delta) > self.rebalance_band * max(abs(target_qty), 1e-12)
        if abs(delta) * price >= 1.0 and (flips or drift):  # ignore dust and tiny resizes
            self._fill(delta, price, now)
        self.reconcile(now)

    def _fill(self, qty: float, price: float, time) -> None:
        px, fee = self.exchange.market_order(qty, price)
        # realized P&L on the part that reduces the existing position
        if self.qty and qty * self.qty < 0:
            closing = min(abs(qty), abs(self.qty)) * (1 if self.qty > 0 else -1)
            self.realized_pnl += closing * (px - self.avg_price)
        new_qty = self.qty + qty
        if new_qty == 0:
            self.avg_price = 0.0
        elif self.qty == 0 or new_qty * self.qty < 0:
            self.avg_price = px
        elif abs(new_qty) > abs(self.qty):
            self.avg_price = (self.avg_price * self.qty + px * qty) / new_qty
        self.realized_pnl -= fee
        self.qty = new_qty
        side = "BUY" if qty > 0 else "SELL"
        self.fills.append(Fill(time, side, abs(qty), px, fee))
        self._log(f"{side} {abs(qty):.6f} {self.symbol} @ {px:.2f} fee={fee:.2f}", time)

    def _log(self, msg: str, time=None) -> None:
        self.log.append(f"[{time}] {msg}" if time is not None else msg)


def replay(trader: PaperTrader, df: pd.DataFrame, warmup: int = 100) -> PaperTrader:
    """Run the paper trader over historical bars as if they arrived live."""
    for i in range(warmup, len(df) + 1):
        trader.on_bar(df.iloc[:i])
    return trader
