"""Perturbaciones deterministas para estresar sujetos experimentales."""

import random

from ..game001.environment import Bar


def _reconstruir(ohlc):
    salida = []
    for (o, h, l, c) in ohlc:
        alto = max(o, h, c)
        bajo = min(o, l, c)
        if bajo <= 0:
            bajo = 0.01
        salida.append(Bar(round(o, 5), round(alto, 5), round(bajo, 5), round(c, 5), 1.0))
    return salida


def aplicar(bars, tipo, semilla=1):
    rng = random.Random(semilla)
    ohlc = [(b.open, b.high, b.low, b.close) for b in bars]
    if tipo == "ninguna":
        return list(bars)
    if tipo == "ruido":
        return _reconstruir([(o * (1 + rng.gauss(0, 0.002)), h * (1 + abs(rng.gauss(0, 0.003))),
                              l * (1 - abs(rng.gauss(0, 0.003))), c * (1 + rng.gauss(0, 0.002)))
                             for o, h, l, c in ohlc])
    if tipo == "huecos":
        return _reconstruir([x for i, x in enumerate(ohlc) if i % 7 != 3])
    if tipo == "regimen_abrupto":
        mitad = len(ohlc) // 2
        return _reconstruir([(o, h * 1.02, l * 0.98, c) for o, h, l, c in ohlc[:mitad]] +
                            [(o, h, l, c * 0.9) for o, h, l, c in ohlc[mitad:]])
    if tipo == "adversario":
        return _reconstruir([(c, max(o, c), min(o, c), o) for o, h, l, c in ohlc])
    if tipo == "config_corrupta":
        raise ValueError("configuracion corrupta simulada")
    raise ValueError("perturbacion desconocida: %s" % tipo)
