"""Pruebas de la contabilidad econÃ³mica por unidad y generaciÃ³n."""
import os
import tempfile
import unittest

try:
    from .helpers import fresh_dir
except ImportError:  # discover -s tests
    from helpers import fresh_dir

from micelio.economy import Ledger


class TestLedger(unittest.TestCase):
    def setUp(self):
        self.root = fresh_dir("ledger-")
        self.path = os.path.join(self.root, "economics.jsonl")
        self.ledger = Ledger(self.path)

    def test_registros_basicos_y_suma(self):
        self.ledger.existence("s1", 1, cents=0.5)
        self.ledger.inference("s1", 1, provider="local", model="offline-heuristic",
                              tokens_in=10, tokens_out=20)
        self.ledger.evaluation("s1", 1, score=0.7, cpu_ms=2.0)
        self.ledger.revenue("s1", 1, usd=0.02)
        self.ledger.contribute("s1", 1, value=0.3)
        self.ledger.capability_value("s1", 1, usd=0.5)
        summary = self.ledger.summary()["total"]
        self.assertEqual(summary["records"], 6)
        self.assertEqual(summary["units"], 1)
        self.assertAlmostEqual(summary["cost_cents"], 0.5)
        self.assertEqual(summary["tokens_in"], 10)
        self.assertEqual(summary["tokens_out"], 20)
        self.assertAlmostEqual(summary["revenue_usd"], 0.02)
        self.assertAlmostEqual(summary["contribution"], 0.3)
        self.assertAlmostEqual(summary["capability_value_usd"], 0.5)
        self.assertAlmostEqual(summary["net_usd"], 0.02 - 0.005)

    def test_costes_estimados_por_proveedor(self):
        local = self.ledger.inference("s1", 1, provider="local", model="offline-heuristic",
                                      tokens_in=1000, tokens_out=1000)
        self.assertEqual(local["cost_cents"], 0.0)
        remote = self.ledger.inference("s1", 1, provider="github_models",
                                       model="openai/gpt-4o-mini",
                                       tokens_in=1_000_000, tokens_out=1_000_000)
        self.assertAlmostEqual(remote["cost_cents"], 75.0)
        self.assertTrue(remote["estimated"])

    def test_agrupacion_por_generacion_y_tipo(self):
        self.ledger.existence("s1", 1, cents=0.5)
        self.ledger.existence("s2", 2, cents=0.5)
        self.ledger.inference("s2", 2, provider="local", model="offline-heuristic",
                              tokens_in=5, tokens_out=5)
        summary = self.ledger.summary()
        self.assertIn(1, summary["by_generation"])
        self.assertIn(2, summary["by_generation"])
        self.assertAlmostEqual(summary["by_generation"][2]["cost_cents"], 0.5)
        self.assertEqual(summary["by_kind"]["inferencia"]["records"], 1)
        self.assertEqual(summary["by_unit"]["s1"]["records"], 1)

    def test_persistencia_jsonl(self):
        self.ledger.existence("s1", 1, cents=0.5)
        self.ledger.inference("s1", 1, provider="deepseek", model="deepseek-chat",
                              tokens_in=100, tokens_out=100)
        reloaded = Ledger(self.path)
        self.assertEqual(len(reloaded.records), 2)
        self.assertEqual(reloaded.summary()["total"]["records"], 2)
        self.assertGreater(reloaded.summary()["total"]["cost_cents"], 0)

    def test_vista_publica(self):
        self.ledger.existence("s1", 1)
        view = self.ledger.public_view()
        self.assertIn("summary", view)
        self.assertEqual(len(view["recent"]), 1)
        self.assertIn("unit_id", view["recent"][0])


if __name__ == "__main__":
    unittest.main()

