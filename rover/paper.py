"""Execute: a bar-by-bar paper trader with the run controls a live desk needs.

Controls mirror a trading monitor:
  - stop(close_positions=True)   -> stop and flatten
  - stop(close_positions=False)  -> stop, keep positions
  - pause_new_orders()           -> keep managing exits, no new entries / adds
A live adapter would replace `_fill` with an exchange call; API keys never leave
the machine running this process.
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
class PaperTrader:
    strategy: Strategy
    symbol: str = "BTCUSDT"
    cash: float = 10_000.0
    fee_bps: float = 10.0
    slippage_bps: float = 2.0
    max_position_frac: float = 1.0  # position sizing: fraction of equity at |signal| = 1
    state: State = State.RUNNING
    qty: float = 0.0
    fills: list[Fill] = field(default_factory=list)
    log: list[str] = field(default_factory=list)
    _last_price: float = 0.0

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
        self._log(f"stopped (close_positions={close_positions})")

    # ---- accounting -----------------------------------------------------
    @property
    def equity(self) -> float:
        return self.cash + self.qty * self._last_price

    def status(self) -> dict:
        return {
            "symbol": self.symbol,
            "strategy": self.strategy.name,
            "state": self.state.value,
            "position_qty": round(self.qty, 6),
            "last_price": round(self._last_price, 2),
            "equity": round(self.equity, 2),
            "fills": len(self.fills),
        }

    # ---- execution ------------------------------------------------------
    def on_bar(self, history: pd.DataFrame) -> None:
        """Feed all bars up to and including the latest closed bar."""
        if self.state == State.STOPPED or len(history) == 0:
            return
        price = float(history["close"].iloc[-1])
        self._last_price = price
        target = float(self.strategy.signal(history).iloc[-1])
        target_qty = target * self.max_position_frac * self.equity / price
        delta = target_qty - self.qty

        if self.state == State.PAUSED:
            # only allow reducing exposure
            if abs(target_qty) >= abs(self.qty) or target_qty * self.qty < 0:
                delta = -self.qty if target_qty * self.qty < 0 else 0.0
        if abs(delta) * price < 1.0:  # ignore dust
            return
        self._fill(delta, price, history.index[-1])

    def _fill(self, qty: float, price: float, time) -> None:
        side = "BUY" if qty > 0 else "SELL"
        slip = self.slippage_bps / 10_000
        px = price * (1 + slip) if qty > 0 else price * (1 - slip)
        fee = abs(qty) * px * self.fee_bps / 10_000
        self.cash -= qty * px + fee
        self.qty += qty
        self.fills.append(Fill(time, side, abs(qty), px, fee))
        self._log(f"{side} {abs(qty):.6f} {self.symbol} @ {px:.2f} fee={fee:.2f}", time)

    def _log(self, msg: str, time=None) -> None:
        self.log.append(f"[{time}] {msg}" if time is not None else msg)


def replay(trader: PaperTrader, df: pd.DataFrame, warmup: int = 100) -> PaperTrader:
    """Run the paper trader over historical bars as if they arrived live."""
    for i in range(warmup, len(df) + 1):
        trader.on_bar(df.iloc[:i])
    return trader
