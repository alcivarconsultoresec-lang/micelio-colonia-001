"""Datos públicos Dukascopy: proveedor y servicio sin depender de red en tests."""

import json
import os
import shutil
import unittest

from micelio.market.dukascopy import ProveedorDukascopy
from micelio.market.mt5.servicio import ejecutar


def _ticks(n=30):
    return [(1762128000.0 + i, 1.09 + i * 1e-5, 1.0901 + i * 1e-5) for i in range(n)]


class DukascopyTests(unittest.TestCase):
    def setUp(self):
        self.raiz = os.path.join(".test-tmp", "duka")
        shutil.rmtree(self.raiz, ignore_errors=True)
        os.makedirs(self.raiz, exist_ok=True)

    def test_proveedor_ordena_y_termina(self):
        p = ProveedorDukascopy(_ticks(5), {"fuente": "dukascopy", "ticks": 5})
        for _ in range(5):
            t = p.tick("EURUSD")
            self.assertLessEqual(t.bid, t.ask)
        with self.assertRaises(StopIteration):
            p.tick("EURUSD")

    def test_servicio_usa_datos_reales_inyectados(self):
        p = ProveedorDukascopy(_ticks(20), {"fuente": "dukascopy", "ticks": 20})
        r = ejecutar("dukascopy", "EURUSD", ticks=10, salida=self.raiz, proveedor=p)
        self.assertEqual(r["filas"], 10)
        filas = [json.loads(l) for l in open(os.path.join(self.raiz, "observaciones.jsonl"), encoding="utf-8")]
        self.assertFalse(filas[0]["mock"])
        self.assertIn(filas[0]["decision"], ("BUY", "SELL", "WAIT"))
        texto = open(os.path.join(self.raiz, "tablero.html"), encoding="utf-8").read()
        self.assertIn("DUKASCOPY", texto)
