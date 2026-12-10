"""Diez familias deterministas de escenarios para GAME-001C.

Cada familia devuelve barras y una comision; no son el mismo generador con otro
nombre: cambian deriva, volatilidad, regimenes, huecos y costes.
"""

import random

from .environment import Bar


def _camino(seed, n, deriva, ruido, saltos=False, bloques=None):
    rng = random.Random(seed)
    precio = 100.0
    barras = []
    for i in range(n):
        d = deriva
        if bloques is not None:
            d = bloques[(i // max(1, n // len(bloques))) % len(bloques)]
        apertura = precio
        cierre = max(1.0, apertura + d + rng.gauss(0, ruido))
        alto = max(apertura, cierre) + abs(rng.gauss(0.03, 0.05))
        bajo = max(0.01, min(apertura, cierre) - abs(rng.gauss(0.03, 0.05)))
        volumen = rng.uniform(0.2, 2.0)
        if saltos and rng.random() < 0.02:
            cierre = max(1.0, apertura + rng.choice([-2.0, 2.0]))
        barras.append(Bar(round(apertura, 5), round(alto, 5), round(bajo, 5),
                          round(cierre, 5), round(volumen, 4)))
        precio = cierre
    return barras


FAMILIAS = {
    "tendencia_alcista": lambda s, n: (_camino(s, n, 0.08, 0.15), 0.02),
    "tendencia_bajista": lambda s, n: (_camino(s, n, -0.08, 0.15), 0.02),
    "lateral": lambda s, n: (_camino(s, n, 0.0, 0.10), 0.02),
    "alta_volatilidad": lambda s, n: (_camino(s, n, 0.0, 0.50), 0.05),
    "baja_volatilidad": lambda s, n: (_camino(s, n, 0.01, 0.05), 0.01),
    "cambio_regimen": lambda s, n: (_camino(s, n, 0.0, 0.20,
                                          bloques=[0.10, -0.10, 0.0, 0.06]), 0.03),
    "falsas_rupturas": lambda s, n: (_camino(s, n, 0.0, 0.25,
                                             bloques=[0.12, -0.12, 0.12, -0.12]), 0.04),
    "ruido_intenso": lambda s, n: (_camino(s, n, 0.0, 0.80), 0.05),
    "baja_actividad": lambda s, n: (_camino(s, n, 0.0, 0.02, saltos=True), 0.02),
    "combinado": lambda s, n: (_camino(s, n, 0.0, 0.30,
                                       bloques=[0.08, 0.0, -0.08, 0.0, 0.04]), 0.03),
}


def generar(nombre, seed=1, n=320):
    if nombre not in FAMILIAS:
        raise ValueError("familia desconocida: %s" % nombre)
    barras, fee = FAMILIAS[nombre](seed, n)
    return {"familia": nombre, "seed": seed, "bars": barras, "fee": fee}
