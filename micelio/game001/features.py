"""Causal numeric features for GAME-001B. No future, no private simulator state."""

import math

VENTANA = 8


def vector(observacion):
    barras = observacion["bars"][-(VENTANA + 1):]
    cierres = [float(b["close"]) for b in barras]
    retornos = []
    for i in range(1, len(cierres)):
        retornos.append(math.log(cierres[i] / cierres[i - 1]) if cierres[i - 1] > 0 else 0.0)
    while len(retornos) < VENTANA:
        retornos.insert(0, 0.0)
    recientes = barras[-4:]
    rangos = [(b["high"] - b["low"]) / max(b["close"], 1e-9) for b in recientes]
    while len(rangos) < 4:
        rangos.insert(0, 0.0)
    equidad = max(float(observacion["equity"]), 1e-9)
    posicion = observacion["position"]
    lado = 0 if posicion is None else int(posicion["side"])
    no_realizado = 0.0 if posicion is None else float(posicion["unrealized"]) / equidad
    return {
        "retornos": retornos[-VENTANA:],
        "rangos": rangos,
        "lado": lado,
        "no_realizado": no_realizado,
        "caja": float(observacion["cash"]) / equidad - 1.0,
        "restante": float(observacion["bars_remaining"]) / 240.0,
    }


def estado(observacion):
    """Discretized state key for tabular Q-learning (small and inspectable)."""
    f = vector(observacion)
    rets = f["retornos"][-3:] if len(f["retornos"]) >= 3 else f["retornos"]
    impulso = sum(rets)
    bucket_impulso = 0 if impulso > 0.001 else (-1 if impulso < -0.001 else 1)
    vol = (sum(r * r for r in rets) / max(len(rets), 1)) ** 0.5
    bucket_vol = 0 if vol < 0.0005 else (1 if vol < 0.0015 else 2)
    bucket_rango = 0 if sum(f["rangos"]) / 4 < 0.001 else 1
    bucket_restante = 0 if f["restante"] > 0.66 else (1 if f["restante"] > 0.33 else 2)
    return "imp%d|vol%d|rng%d|lado%d|rest%d" % (
        bucket_impulso, bucket_vol, bucket_rango, f["lado"], bucket_restante)
