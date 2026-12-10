"""Proveedor mock determinista: permite probar todo sin terminal ni broker."""

import random

from .contratos import CuentaInfo, SimboloInfo, TerminalInfo, Tick


class ProveedorMock:
    def __init__(self, semilla=7):
        self.semilla = semilla
        self.rng = random.Random(semilla)
        self._simbolos = [
            SimboloInfo("EURUSD", "Euro / Dólar", 5, 0.8, True),
            SimboloInfo("GBPUSD", "Libra / Dólar", 5, 1.1, True),
            SimboloInfo("XAUUSD", "Oro / Dólar", 2, 25.0, True),
        ]
        self._precio = {"EURUSD": 1.09, "GBPUSD": 1.27, "XAUUSD": 2400.0}

    def terminal(self):
        return TerminalInfo("MOCK", 0, True, "mock://", False)

    def cuenta(self):
        return CuentaInfo(1, "MOCK-DEMO", "DEMO", 10000.0, "USD", 100)

    def simbolos(self):
        return list(self._simbolos)

    def tick(self, simbolo):
        if simbolo not in self._precio:
            raise KeyError("símbolo no disponible: %s" % simbolo)
        self._precio[simbolo] = max(0.01, self._precio[simbolo] * (1 + self.rng.gauss(0, 0.0005)))
        medio = self._precio[simbolo]
        spread = 0.0001 if simbolo != "XAUUSD" else 0.05
        return Tick(simbolo, 0.0, round(medio - spread / 2, 6), round(medio + spread / 2, 6))

    def barras(self, simbolo, cantidad=100):
        if simbolo not in self._precio:
            raise KeyError("símbolo no disponible: %s" % simbolo)
        salida = []
        precio = self._precio[simbolo]
        for i in range(cantidad):
            apertura = precio
            cierre = max(0.01, apertura * (1 + self.rng.gauss(0, 0.0008)))
            alto = max(apertura, cierre) * (1 + abs(self.rng.gauss(0, 0.0003)))
            bajo = min(apertura, cierre) * (1 - abs(self.rng.gauss(0, 0.0003)))
            salida.append({"ts": float(i), "open": round(apertura, 6), "high": round(alto, 6),
                           "low": round(bajo, 6), "close": round(cierre, 6),
                           "volume": float(self.rng.randint(1, 100))})
            precio = cierre
        self._precio[simbolo] = precio
        return salida

    def enviar_orden(self, *args, **kwargs):
        raise PermissionError("Entrega 1 es solo lectura: ejecución no habilitada")
