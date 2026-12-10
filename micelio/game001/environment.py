"""GAME-001A: deterministic, dependency-free toy market game.

The learner receives only a rolling window of raw bars and account state.
No indicators, labels, financial strategies, or future bars are exposed.
This is a game environment, not a market simulator calibrated for trading.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import random
from typing import Any


ACTIONS = {"WAIT", "HOLD", "OPEN_LONG", "OPEN_SHORT", "CLOSE"}


@dataclass(frozen=True)
class Bar:
    open: float
    high: float
    low: float
    close: float
    volume: float


def synthetic_bars(seed: int, count: int = 512) -> list[Bar]:
    """Create repeatable price-like sequences with changing hidden regimes."""
    if count < 3:
        raise ValueError("count must be at least 3")
    rng = random.Random(seed)
    price = 100.0
    bars: list[Bar] = []
    drift = 0.0
    regime_length = 0
    for _ in range(count):
        if regime_length <= 0:
            drift = rng.choice((-0.12, -0.04, 0.0, 0.04, 0.12))
            regime_length = rng.randint(18, 75)
        regime_length -= 1
        opening = price
        change = drift + rng.gauss(0.0, 0.22)
        closing = max(1.0, opening + change)
        wick_up = abs(rng.gauss(0.08, 0.08))
        wick_down = abs(rng.gauss(0.08, 0.08))
        bars.append(Bar(
            open=round(opening, 5),
            high=round(max(opening, closing) + wick_up, 5),
            low=round(max(0.01, min(opening, closing) - wick_down), 5),
            close=round(closing, 5),
            volume=round(rng.uniform(0.5, 2.0), 4),
        ))
        price = closing
    return bars


class Game001:
    """One-position episodic environment with explicit, reproducible accounting.

    An action is selected from the current observation and executed at the
    *next* bar's open. The next bar's close becomes the new mark. One unit,
    no leverage, fixed per-side fee. Terminal positions are liquidated.
    """

    def __init__(
        self,
        bars: list[Bar] | None = None,
        *,
        seed: int = 1,
        episode_length: int = 240,
        window: int = 32,
        initial_cash: float = 10_000.0,
        fee: float = 0.02,
        positive_close_bonus: float = 0.10,
    ):
        self._provided_bars = bars
        self.seed = seed
        self.episode_length = episode_length
        self.window = window
        self.initial_cash = initial_cash
        self.fee = fee
        self.positive_close_bonus = positive_close_bonus
        if episode_length < 2 or window < 1:
            raise ValueError("episode_length >= 2 and window >= 1 required")
        if initial_cash <= 0 or fee < 0:
            raise ValueError("initial_cash must be positive and fee nonnegative")
        self.reset(seed)

    def reset(self, seed: int | None = None) -> dict[str, Any]:
        if seed is not None:
            self.seed = seed
        source = self._provided_bars or synthetic_bars(
            self.seed, self.episode_length + self.window + 2
        )
        if len(source) < self.window + self.episode_length:
            raise ValueError("not enough bars for the requested window and episode")
        self.bars = source
        self.start = self.window - 1
        self.index = self.start
        self.end = min(self.start + self.episode_length, len(source) - 1)
        self.cash = float(self.initial_cash)
        self.position: dict[str, float | int] | None = None
        self.closed_trades: list[dict[str, float | int | bool]] = []
        self.done = False
        self.total_reward = 0.0
        return self.observe()

    def _unrealized(self, mark: float) -> float:
        if self.position is None:
            return 0.0
        return int(self.position["side"]) * (
            mark - float(self.position["entry"])
        )

    def equity(self, mark: float | None = None) -> float:
        price = self.bars[self.index].close if mark is None else mark
        return self.cash + self._unrealized(price)

    def observe(self) -> dict[str, Any]:
        current = self.bars[self.index]
        start = max(0, self.index - self.window + 1)
        return {
            "bars": [asdict(bar) for bar in self.bars[start:self.index + 1]],
            "bar_index": self.index,
            "bars_remaining": self.end - self.index,
            "cash": round(self.cash, 5),
            "equity": round(self.equity(current.close), 5),
            "position": None if self.position is None else {
                "side": int(self.position["side"]),
                "entry": float(self.position["entry"]),
                "unrealized": round(self._unrealized(current.close), 5),
            },
            "actions": sorted(ACTIONS),
        }

    def snapshot(self) -> dict[str, Any]:
        return {
            "seed": self.seed,
            "index": self.index,
            "end": self.end,
            "cash": self.cash,
            "position": self.position.copy() if self.position else None,
            "closed_trades": list(self.closed_trades),
            "done": self.done,
            "total_reward": self.total_reward,
        }

    def step(self, action: str) -> tuple[dict[str, Any], float, bool, dict[str, Any]]:
        if self.done:
            raise RuntimeError("episode already terminated; call reset()")
        action = action.upper()
        if action not in ACTIONS:
            raise ValueError(f"unknown action: {action}")
        if action in {"OPEN_LONG", "OPEN_SHORT"} and self.position is not None:
            raise ValueError("close the current position before opening another")
        if action == "CLOSE" and self.position is None:
            raise ValueError("there is no open position to close")

        old_equity = self.equity()
        next_index = min(self.index + 1, self.end)
        next_bar = self.bars[next_index]
        execution_price = next_bar.open
        info: dict[str, Any] = {"action": action, "execution_price": execution_price}

        if action in {"OPEN_LONG", "OPEN_SHORT"}:
            side = 1 if action == "OPEN_LONG" else -1
            self.cash -= self.fee
            self.position = {"side": side, "entry": execution_price, "entry_fee": self.fee}
            info["opened"] = True
        elif action == "CLOSE":
            trade = self._close(execution_price)
            info["closed_trade"] = trade
        # WAIT and HOLD both advance the world without changing the position.

        self.index = next_index
        terminated = self.index >= self.end
        if terminated and self.position is not None:
            trade = self._close(next_bar.close)
            info["terminal_liquidation"] = trade

        new_equity = self.equity(next_bar.close)
        reward = new_equity - old_equity
        closed = info.get("closed_trade") or info.get("terminal_liquidation")
        if closed and closed["net"] > 0:
            reward += self.positive_close_bonus
        self.total_reward += reward
        self.done = terminated
        info.update({
            "cash": round(self.cash, 5),
            "equity": round(new_equity, 5),
            "closed_trades": len(self.closed_trades),
            "realized_net": round(sum(t["net"] for t in self.closed_trades), 5),
        })
        return self.observe(), round(reward, 8), self.done, info

    def _close(self, price: float) -> dict[str, float | int | bool]:
        assert self.position is not None
        side = int(self.position["side"])
        gross = side * (price - float(self.position["entry"]))
        entry_fee = float(self.position.get("entry_fee", 0.0))
        net = gross - entry_fee - self.fee
        self.cash += gross - self.fee
        trade = {
            "side": side,
            "entry": float(self.position["entry"]),
            "exit": float(price),
            "gross": round(gross, 8),
            "net": round(net, 8),
            "positive": net > 0,
        }
        self.closed_trades.append(trade)
        self.position = None
        return trade
