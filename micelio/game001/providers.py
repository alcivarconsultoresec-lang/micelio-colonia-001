"""Market data providers for GAME-001.

A provider supplies the observation sequence (bars) and the prices/times at
which orders can be filled. It never computes rewards or decisions.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import random
from typing import Iterable

from .environment import Bar, synthetic_bars


@dataclass(frozen=True)
class Tick:
    ts: float
    bid: float
    ask: float


def validate_ticks(ticks: Iterable[Tick]) -> list[Tick]:
    """Reject invalid feeds at the boundary instead of silently fixing them."""
    salida: list[Tick] = []
    anterior = None
    for tick in ticks:
        if not (math.isfinite(tick.ts) and math.isfinite(tick.bid) and math.isfinite(tick.ask)):
            raise ValueError("tick no finito: %r" % (tick,))
        if tick.ts <= (anterior if anterior is not None else -math.inf):
            raise ValueError("timestamps no estrictamente crecientes: %r" % (tick,))
        if tick.bid <= 0 or tick.ask <= 0:
            raise ValueError("precio no positivo: %r" % (tick,))
        if tick.bid > tick.ask:
            raise ValueError("bid mayor que ask: %r" % (tick,))
        salida.append(tick)
        anterior = tick.ts
    return salida


class BarProvider:
    """Deterministic bar feed. Execution at the Open of the next bar."""

    def __init__(self, bars: list[Bar]):
        if len(bars) < 3:
            raise ValueError("se necesitan al menos 3 barras")
        self.bars = list(bars)

    @classmethod
    def synthetic(cls, seed: int, count: int) -> "BarProvider":
        return cls(synthetic_bars(seed, count))

    def close_time(self, index: int) -> float:
        return float(index)

    def execute(self, index: int, action: str, position_side: int = 0) -> float:
        """Fill at the Open of the next bar; bid == ask (documented fixture)."""
        if index + 1 >= len(self.bars):
            raise ValueError("no hay barra siguiente para ejecutar")
        return float(self.bars[index + 1].open)

    def mark(self, index: int, side: int) -> float:
        return float(self.bars[index].close)

    def terminal_price(self, index: int, side: int) -> float:
        return float(self.bars[index].close)


class TickProvider:
    """Deterministic synthetic tick feed built from a bar path.

    Three ticks per bar at offsets 0.0, 0.5, 0.9 of the bar; the decision point
    of bar i happens after its last tick. A fill uses the first tick strictly
    *after* that instant and the correct Bid/Ask side. This is a fixture, not
    historical data.
    """

    def __init__(self, bars: list[Bar], spread: float = 0.10):
        self.bars = list(bars)
        self.spread = spread
        gen = random.Random(12345)
        ticks: list[Tick] = []
        for indice, bar in enumerate(self.bars):
            for orden, precio in enumerate((bar.open, (bar.open + bar.close) / 2, bar.close)):
                if indice > 0 and orden == 0:
                    precio = self.bars[indice - 1].close
                mid = max(0.01, float(precio))
                ruido = gen.uniform(-0.01, 0.01)
                bid = round(mid + ruido - self.spread / 2, 6)
                ask = round(mid + ruido + self.spread / 2, 6)
                if bid <= 0:
                    bid, ask = 0.01, 0.01 + self.spread
                ticks.append(Tick(ts=float(indice) + 0.1 * (orden + 1), bid=bid, ask=ask))
        self.ticks = validate_ticks(ticks)
        self._primero_por_barra = [3 * i for i in range(len(self.bars))]

    def close_time(self, index: int) -> float:
        return self.ticks[3 * index + 2].ts

    def _fill_tick(self, index: int) -> Tick:
        corte = self.close_time(index)
        for tick in self.ticks:
            if tick.ts > corte:
                return tick
        raise ValueError("no hay tick posterior al instante de decisión")

    def execute(self, index: int, action: str, position_side: int = 0) -> float:
        tick = self._fill_tick(index)
        if action == "OPEN_LONG":
            compra = True
        elif action == "OPEN_SHORT":
            compra = False
        elif action == "CLOSE":
            compra = position_side < 0  # cerrar corto = comprar al Ask
        else:
            compra = False
        return float(tick.ask if compra else tick.bid)

    def mark(self, index: int, side: int) -> float:
        tick = self.ticks[3 * index + 2]
        return float(tick.bid if side >= 0 else tick.ask)

    def terminal_price(self, index: int, side: int) -> float:
        tick = self.ticks[3 * index + 2]
        return float(tick.bid if side >= 0 else tick.ask)


def from_bars(bars: list[Bar] | None, seed: int, count: int):
    return BarProvider(bars) if bars else BarProvider.synthetic(seed, count)
