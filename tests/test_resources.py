"""Pruebas del pool de recursos y su distribuciÃ³n entre castas."""
import os
import tempfile
import unittest

try:
    from .helpers import fresh_dir
except ImportError:  # discover -s tests
    from helpers import fresh_dir

from micelio.resources import ResourcePool


def spore(sid, role="analista", score=0.7):
    return {"spore_id": sid, "role": role,
            "evaluation": {"score": score}}


class TestResources(unittest.TestCase):
    def setUp(self):
        self.root = fresh_dir("res-")
        self.pool = ResourcePool(self.root, capacity=120.0, regen=30.0, child_cost=6.0)

    def test_distribucion_total_y_por_castas(self):
        spores = [spore("a", "exploradora", 0.8), spore("b", "estabilizadora", 0.6),
                  spore("c", "analista", 0.7)]
        summary = self.pool.distribute(spores, 1)
        self.assertEqual(summary["allocated"], 3)
        self.assertAlmostEqual(summary["available"], 120.0)
        allocations = self.pool.state["allocations"]
        self.assertAlmostEqual(sum(allocations.values()), summary["available"], places=2)
        self.assertGreater(allocations["a"], allocations["b"],
                           "la exploradora debe recibir mÃ¡s que la estabilizadora")

    def test_escasez_y_alerta(self):
        pool = ResourcePool(fresh_dir("res-esc-"), capacity=2.0,
                            regen=0.0, child_cost=6.0)
        spores = [spore(f"s{i}") for i in range(5)]
        summary = pool.distribute(spores, 1)
        self.assertTrue(summary["scarcity"])
        self.assertTrue(summary["starved"])
        self.assertEqual(pool.children_affordable(3), 0)

    def test_consumo_y_regeneracion(self):
        self.pool.distribute([spore("a")], 1)
        before = self.pool.available()
        self.pool.consume(10.0, note="prueba")
        self.assertAlmostEqual(self.pool.available(), before - 10.0)
        gained = self.pool.regenerate()
        self.assertGreater(gained, 0)
        self.pool.consume(1000.0)
        self.assertEqual(self.pool.available(), 0.0)
        self.pool.regenerate()
        self.assertGreater(self.pool.available(), 0.0)

    def test_tope_de_capacidad(self):
        self.pool.consume(-5.0)  # no-op defensivo
        self.pool.state["available"] = 119.0
        self.pool.regenerate()
        self.assertLessEqual(self.pool.available(), self.pool.capacity)

    def test_persistencia_y_resumen(self):
        self.pool.distribute([spore("a")], 1)
        self.pool.consume(6.0, note="reproducciÃ³n")
        reloaded = ResourcePool(self.root)
        self.assertGreater(reloaded.available(), 0)
        summary = reloaded.summary()
        self.assertEqual(summary["engine"], "micelio-resources-3.0")
        self.assertIn("totals", summary)
        self.assertLessEqual(len(summary["history_tail"]), 5)


if __name__ == "__main__":
    unittest.main()

