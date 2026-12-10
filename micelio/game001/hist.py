"""Proveedor histórico real Bid/Ask desde CSV de ticks Dukascopy.

Formato de entrada: ts_ms, ask, bid (por línea). Decisiones al cierre de barra
de un minuto; ejecución en el primer tick estrictamente posterior. Split
cronológico por rangos de tiempo disjuntos.
"""

import glob
import os

from .environment import Bar


def cargar_ticks(simbolo, directorio="experimentos/trading/datos", max_ticks=None):
    rutas = sorted(glob.glob(os.path.join(directorio, "%s_*_ticks.csv" % simbolo)))
    if not rutas:
        raise FileNotFoundError("sin ticks para %s en %s" % (simbolo, directorio))
    ticks = []
    for ruta in rutas:
        with open(ruta, "r", encoding="utf-8") as fh:
            for linea in fh:
                partes = linea.strip().split(",")
                if len(partes) != 3:
                    continue
                ts, ask, bid = float(partes[0]), float(partes[1]), float(partes[2])
                if not (ask > 0 and bid > 0 and ask >= bid):
                    raise ValueError("tick invalido en %s: %r" % (ruta, linea.strip()))
                if ticks and ts <= ticks[-1][0]:
                    raise ValueError("timestamps no crecientes en %s" % ruta)
                ticks.append((ts / 1000.0, bid, ask))
                if max_ticks and len(ticks) >= max_ticks:
                    return ticks
    return ticks


def construir_barras(ticks):
    barras = []
    actual = None
    for ts, bid, ask in ticks:
        minuto = int(ts // 60) * 60
        medio = (bid + ask) / 2.0
        if actual is None or actual["ts"] != minuto:
            if actual is not None:
                barras.append(actual)
            actual = {"ts": minuto, "open": medio, "high": medio, "low": medio,
                      "close": medio, "volume": 1.0}
        else:
            actual["high"] = max(actual["high"], medio)
            actual["low"] = min(actual["low"], medio)
            actual["close"] = medio
            actual["volume"] += 1.0
    if actual is not None:
        barras.append(actual)
    return [Bar(b["open"], b["high"], b["low"], b["close"], b["volume"]) for b in barras], barras


class ProvHist:
    def __init__(self, simbolo, ticks):
        if len(ticks) < 10:
            raise ValueError("se necesitan al menos 10 ticks")
        self.simbolo = simbolo
        self.ticks = list(ticks)
        self.bars, self._barras = construir_barras(self.ticks)
        self.provider_spec = {"tipo": "hist_bidask", "simbolo": simbolo}

    def close_time(self, index):
        return self._barras[index]["ts"] + 60.0

    def _tick_despues(self, index):
        corte = self._barras[index]["ts"] + 59.999
        for ts, bid, ask in self.ticks:
            if ts > corte:
                return ts, bid, ask
        raise ValueError("sin tick posterior al cierre de la barra %d" % index)

    def execute(self, index, action, position_side=0):
        _, bid, ask = self._tick_despues(index)
        if action == "OPEN_LONG":
            return ask
        if action == "OPEN_SHORT":
            return bid
        if action == "CLOSE":
            return ask if position_side < 0 else bid
        if action == "WAIT":
            return self.mark(index, position_side)
        raise ValueError("accion sin ejecucion: %s" % action)

    def mark(self, index, side):
        ts_corte = self._barras[index]["ts"] + 59.999
        ultimo = None
        for ts, bid, ask in self.ticks:
            if ts <= ts_corte:
                ultimo = (bid, ask)
            else:
                break
        if ultimo is None:
            raise ValueError("sin tick para marcar la barra %d" % index)
        return ultimo[0] if side >= 0 else ultimo[1]

    def terminal_price(self, index, side):
        return self.mark(index, side)


def particion(ticks, fraccion=0.7):
    corte = int(len(ticks) * fraccion)
    train, resto = ticks[:corte], ticks[corte:]
    val = resto[: len(resto) // 2]
    test = resto[len(resto) // 2:]
    assert train[-1][0] < val[0][0] <= val[-1][0] < test[0][0], "split no cronologico"
    return {"train": train, "val": val, "test": test}
