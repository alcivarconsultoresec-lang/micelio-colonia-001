"""Bucle de esporas que aprenden de operaciones ejecutadas por Freqtrade.

La plataforma externa es autoridad de órdenes, fills, posiciones y P&L.
MICELIO decide entrar/esperar/salir y actualiza Q únicamente con profit_abs
de operaciones cerradas reportadas por Freqtrade. Spot: LONG solamente.
"""

from __future__ import annotations

import json
import os
import random
import time
import urllib.parse
import urllib.request
from pathlib import Path

from .freqtrade import FreqtradeClient, FreqtradeSafetyError


BINANCE_BOOK = "https://api.binance.com/api/v3/ticker/bookTicker?symbol="


def precio_libro(symbol: str, timeout: float = 8.0) -> tuple[float, float]:
    req = urllib.request.Request(
        BINANCE_BOOK + urllib.parse.quote(symbol),
        headers={"User-Agent": "MICELIO-Freqtrade-Colony/1.0"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as response:
        data = json.loads(response.read().decode("utf-8"))
    return float(data["bidPrice"]), float(data["askPrice"])


def extraer_trades(payload):
    """Normaliza respuestas Freqtrade que pueden venir envueltas o como lista."""
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in ("trades", "data"):
            if isinstance(payload.get(key), list):
                return payload[key]
    return []


class EsporaFreqtrade:
    def __init__(self, identidad, pair, symbol, stake=50.0, seed=1,
                 state_dir=None, epsilon=0.20, alpha=0.10, gamma=0.90):
        self.identidad = identidad
        self.pair = pair
        self.symbol = symbol
        self.stake = float(stake)
        self.rng = random.Random(seed)
        self.epsilon = float(epsilon)
        self.alpha = float(alpha)
        self.gamma = float(gamma)
        self.q = {}
        self.prices = []
        self.pending_state = None
        self.pending_exit_state = None
        self.pending_trade_id = None
        self.seen_trade_ids = set()
        self.cycles = 0
        self.updates = 0
        self.entries = 0
        self.exits = 0
        self.errors = 0
        self.last_action = "INIT"
        self.last_reward = 0.0
        self.last_price = None
        self.state_dir = Path(state_dir or os.getenv(
            "MICELIO_FREQTRADE_STATE", ".runs/freqtrade-colonia"
        ))
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.state_dir / (identidad + ".json")
        self._load()

    @property
    def entry_tag(self):
        return "micelio-" + self.identidad

    def _load(self):
        if not self.path.exists():
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            self.q = {key: {a: float(v) for a, v in row.items()}
                      for key, row in data.get("q", {}).items()}
            self.epsilon = float(data.get("epsilon", self.epsilon))
            self.pending_state = data.get("pending_state")
            self.pending_exit_state = data.get("pending_exit_state")
            self.pending_trade_id = data.get("pending_trade_id")
            self.seen_trade_ids = set(str(x) for x in data.get("seen_trade_ids", []))
            self.cycles = int(data.get("cycles", 0))
            self.updates = int(data.get("updates", 0))
            self.entries = int(data.get("entries", 0))
            self.exits = int(data.get("exits", 0))
        except (OSError, ValueError, TypeError):
            # A corrupt state file must not prevent safe startup.
            self.errors += 1

    def save(self):
        data = {
            "identity": self.identidad, "pair": self.pair,
            "q": self.q, "epsilon": self.epsilon,
            "pending_state": self.pending_state,
            "pending_exit_state": self.pending_exit_state,
            "pending_trade_id": self.pending_trade_id,
            "seen_trade_ids": sorted(self.seen_trade_ids),
            "cycles": self.cycles, "updates": self.updates,
            "entries": self.entries, "exits": self.exits,
            "saved_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)

    def state(self, bid, ask):
        mid = (bid + ask) / 2.0
        self.prices.append(mid)
        self.prices = self.prices[-12:]
        if len(self.prices) < 6:
            trend = "warming"
        else:
            change = (self.prices[-1] - self.prices[-6]) / self.prices[-6]
            trend = "up" if change > 0.0003 else ("down" if change < -0.0003 else "flat")
        spread_bps = ((ask - bid) / mid) * 10000 if mid else 0.0
        spread = "wide" if spread_bps > 8 else "normal"
        return f"{trend}|{spread}"

    def _row(self, state):
        return self.q.setdefault(state, {"WAIT": 0.0, "BUY": 0.0, "CLOSE": 0.0})

    def choose(self, state, has_position):
        allowed = ("WAIT", "CLOSE") if has_position else ("WAIT", "BUY")
        row = self._row(state)
        if self.rng.random() < self.epsilon:
            return self.rng.choice(allowed)
        return max(allowed, key=lambda action: (row[action], action))

    def learn(self, state, action, reward, next_state=None,
              next_actions=("WAIT", "BUY")):
        row = self._row(state)
        target = float(reward)
        if next_state is not None:
            next_row = self._row(next_state)
            target += self.gamma * max(next_row[a] for a in next_actions)
        row[action] += self.alpha * (target - row[action])
        self.updates += 1
        self.last_reward = float(reward)
        self.epsilon = max(0.03, self.epsilon * 0.999)

    def _own_open_trade(self, client):
        status = client._request("/status")
        if not isinstance(status, list):
            raise RuntimeError("Respuesta inesperada en /status de Freqtrade.")
        matches = [
            trade for trade in status
            if trade.get("pair") == self.pair
            and (trade.get("enter_tag") or trade.get("entry_tag")) == self.entry_tag
        ]
        if len(matches) > 1:
            raise RuntimeError("Más de una posición abierta para la misma espora.")
        return matches[0] if matches else None

    def _learn_closed_trades(self, client):
        trades = extraer_trades(client._request("/trades"))
        changed = False
        for trade in trades:
            tag = trade.get("enter_tag") or trade.get("entry_tag")
            trade_id = str(trade.get("trade_id", trade.get("id", "")))
            is_open = trade.get("is_open", False)
            if tag != self.entry_tag or not trade_id or is_open:
                continue
            if trade_id in self.seen_trade_ids:
                continue
            profit = trade.get("profit_abs")
            if profit is None:
                # Do not train from a missing or guessed reward.
                continue
            reward = float(profit)
            entry_state = self.pending_state or "unknown|normal"
            exit_state = self.pending_exit_state
            if exit_state is not None:
                # Terminal reward updates the exit decision; entry receives
                # discounted value of the flat-state choices available next.
                self.learn(exit_state, "CLOSE", reward)
                self.learn(entry_state, "BUY", 0.0, next_state=exit_state,
                           next_actions=("WAIT", "BUY"))
            else:
                self.learn(entry_state, "BUY", reward)
            self.last_reward = reward
            self.seen_trade_ids.add(trade_id)
            self.pending_state = None
            self.pending_exit_state = None
            self.pending_trade_id = None
            changed = True
        if changed:
            self.save()

    def step(self, client: FreqtradeClient, bid: float, ask: float):
        config = client._exigir_simulacion()
        if config.get("trading_mode") != "spot":
            raise FreqtradeSafetyError("La colonia inicial exige Freqtrade Spot.")
        if self.pair not in client._request("/whitelist").get("whitelist", []):
            raise FreqtradeSafetyError(f"Par no autorizado: {self.pair}")

        self._learn_closed_trades(client)
        open_trade = self._own_open_trade(client)
        state = self.state(bid, ask)
        action = self.choose(state, open_trade is not None)
        # Freqtrade may still be filling an entry or exit order. Do not issue
        # another force-exit while the exchange simulator reports an open order.
        if open_trade is not None and open_trade.get("has_open_orders"):
            action = "WAIT"
        result = None

        if open_trade is None and action == "BUY":
            result = client.abrir(
                self.pair, self.stake, self.entry_tag, side="long"
            )
            self.pending_state = state
            self.pending_trade_id = result.get("trade_id", result.get("id"))
            self.entries += 1
        elif open_trade is not None and action == "CLOSE":
            trade_id = open_trade.get("trade_id", open_trade.get("id"))
            self.pending_exit_state = state
            result = client.cerrar(trade_id)
            self.exits += 1

        self.cycles += 1
        self.last_action = action
        self.last_price = (bid + ask) / 2.0
        self.save()
        return {
            "espora": self.identidad, "pair": self.pair, "state": state,
            "action": action, "position": "LONG" if open_trade else "FLAT",
            "trade_id": (open_trade or {}).get("trade_id", (open_trade or {}).get("id")),
            "result": result, "cycles": self.cycles, "q_updates": self.updates,
            "epsilon": round(self.epsilon, 4), "last_reward": self.last_reward,
        }


class ColoniaFreqtrade:
    """Dos esporas Q-learning conectadas al motor externo Freqtrade."""

    def __init__(self, client=None, state_dir=None, stake=50.0, seed=100):
        self.client = client or FreqtradeClient()
        self.esporas = [
            EsporaFreqtrade("alfa", "BTC/USDT", "BTCUSDT", stake, seed + 1, state_dir),
            EsporaFreqtrade("beta", "ETH/USDT", "ETHUSDT", stake, seed + 2, state_dir),
        ]

    def ciclo(self):
        results = []
        for spore in self.esporas:
            try:
                bid, ask = precio_libro(spore.symbol)
                results.append(spore.step(self.client, bid, ask))
            except Exception as exc:  # keep the other spores alive
                spore.errors += 1
                results.append({
                    "espora": spore.identidad, "pair": spore.pair,
                    "error": f"{type(exc).__name__}: {exc}",
                    "errors": spore.errors,
                })
                spore.save()
        return results

    def estado(self):
        remote = self.client.estado()
        return {
            "plataforma": "Freqtrade", "conexion": remote,
            "esporas": [{
                "identidad": s.identidad, "pair": s.pair,
                "cycles": s.cycles, "q_updates": s.updates,
                "entries": s.entries, "exits": s.exits,
                "epsilon": round(s.epsilon, 4),
                "q_states": len(s.q), "last_action": s.last_action,
                "last_reward": s.last_reward,
            } for s in self.esporas],
        }

    def run(self, interval=5.0, max_cycles=None):
        completed = 0
        status_path = self.esporas[0].state_dir / "estado.json"
        while max_cycles is None or completed < max_cycles:
            results = self.ciclo()
            completed += 1
            snapshot = {
                "cycle": completed,
                "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "platform": "Freqtrade dry-run",
                "results": results,
            }
            tmp = status_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, status_path)
            print(json.dumps(snapshot, ensure_ascii=False), flush=True)
            time.sleep(interval)


if __name__ == "__main__":
    ColoniaFreqtrade().run()
