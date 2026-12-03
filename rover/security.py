"""Your funds. Your keys. Your execution.

- Non-custodial: funds stay in the exchange account; this code never moves them out.
- Local API key storage: keys are read from environment variables on the machine
  running the strategy (local computer or your own VPS), never from the repo.
- Least privilege: read + trade permissions only, withdrawals disabled.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

SUPPORTED_EXCHANGES = ["binance", "okx", "bybit", "bitget", "gateio"]
SUPPORTED_AGENTS = ["Codex", "Claude Code", "Cursor", "WorkBuddy (preview)"]
RUN_TARGETS = ["local", "vps"]


@dataclass
class KeyPermissions:
    read: bool
    trade: bool
    withdraw: bool


@dataclass
class ApiCredentials:
    exchange: str
    key: str
    secret: str

    def masked(self) -> str:
        return f"{self.exchange}:{self.key[:4]}…{self.key[-2:]}" if len(self.key) > 6 else "****"

    def __repr__(self) -> str:  # never print secrets
        return f"ApiCredentials({self.masked()})"


def load_credentials(exchange: str) -> ApiCredentials:
    """Read <EXCHANGE>_API_KEY / <EXCHANGE>_API_SECRET from the environment."""
    ex = exchange.lower()
    if ex not in SUPPORTED_EXCHANGES:
        raise ValueError(f"unsupported exchange {exchange!r}; supported: {SUPPORTED_EXCHANGES}")
    key = os.environ.get(f"{ex.upper()}_API_KEY")
    secret = os.environ.get(f"{ex.upper()}_API_SECRET")
    if not key or not secret:
        raise KeyError(f"set {ex.upper()}_API_KEY and {ex.upper()}_API_SECRET on this machine")
    return ApiCredentials(ex, key, secret)


def check_permissions(perms: KeyPermissions) -> list[str]:
    """Return a list of problems; empty means the key is safe to use."""
    problems = []
    if perms.withdraw:
        problems.append("withdrawals must be disabled on this API key")
    if not perms.read:
        problems.append("read permission is required to monitor orders and positions")
    if not perms.trade:
        problems.append("trade permission is required to place orders")
    return problems


def deployment_checklist(exchange: str, target: str, mode: str, perms: KeyPermissions) -> dict:
    """Pre-flight check before running a strategy."""
    issues = check_permissions(perms)
    if exchange.lower() not in SUPPORTED_EXCHANGES:
        issues.append(f"exchange {exchange!r} not supported")
    if target not in RUN_TARGETS:
        issues.append(f"run target must be one of {RUN_TARGETS}")
    if mode == "live":
        issues.append("verify in paper first; live starts only after explicit approval")
    return {
        "exchange": exchange,
        "target": target,
        "mode": mode,
        "ok": not issues,
        "issues": issues,
        "reminder": "Keep the device and its exchange connection online.",
    }
