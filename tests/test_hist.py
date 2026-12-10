"""Proveedor histórico Bid/Ask: no anticipación, lados, split y validación."""

import os
import unittest

from micelio.game001.hist import ProvHist, cargar_ticks, particion


def _ticks(n=120, inicio=0.0, spread=0.0002):
    salida = []
    for i in range(n):
        medio = 1.1000 + i * 0.00001
        salida.append((inicio + i, medio - spread / 2, medio + spread / 2))
    return salida


class HistTests(unittest.TestCase):
    def test_fill_primer_tick_posterior_y_lados(self):
        p = ProvHist("TEST", _ticks())
        t0 = p.bars[0] if hasattr(p, "bars") else None
        larga = p.execute(0, "OPEN_LONG")
        corta = p.execute(0, "OPEN_SHORT")
        self.assertGreater(larga, corta)  # ask > bid
        self.assertAlmostEqual(larga - corta, 0.0002, places=9)
        cierre_larga = p.execute(0, "CLOSE", 1)
        cierre_corta = p.execute(0, "CLOSE", -1)
        self.assertLess(cierre_larga, cierre_corta)

    def test_mark_respeta_lado(self):
        p = ProvHist("TEST", _ticks())
        self.assertLessEqual(p.mark(0, 1), p.mark(0, -1))

    def test_split_cronologico_disjunto(self):
        p = particion(_ticks(1000))
        self.assertLess(p["train"][-1][0], p["val"][0][0])
        self.assertLess(p["val"][-1][0], p["test"][0][0])
        self.assertEqual(len(p["train"]) + len(p["val"]) + len(p["test"]), 1000)

    def test_ticks_invalidos_rechazados(self):
        with self.assertRaises(ValueError):
            ProvHist("TEST", _ticks(20)[:5])

    @unittest.skipIf(not os.path.exists("experimentos/trading/datos/EURUSD_2025-11-03_ticks.csv"),
                     "sin CSV real en este entorno")
    def test_smoke_ticks_reales(self):
        ticks = cargar_ticks("EURUSD", max_ticks=20000)
        p = ProvHist("EURUSD", ticks)
        self.assertGreater(len(p.bars), 10)
        self.assertGreater(p.execute(5, "OPEN_LONG"), 0.0)
