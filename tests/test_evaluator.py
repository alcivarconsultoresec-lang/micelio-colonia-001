"""Pruebas del evaluador objetivo de esporas."""
import unittest

from micelio.evaluator import (CAPABILITY_POOL, MAX_SCORE, MIN_SCORE,
                               SporeEvaluator)


def genome(temp=0.7, expl=0.3, mut=0.1, caps=None, generation=1):
    return {
        "id": "g_test",
        "objetivo": "general",
        "especialidad": "analisis_texto",
        "generacion": generation,
        "capacidades": list(caps or []),
        "estrategia": {"temperatura": temp, "exploracion": expl, "tasa_mutacion": mut},
    }


class TestEvaluator(unittest.TestCase):
    def setUp(self):
        self.evaluator = SporeEvaluator()

    def test_determinismo(self):
        first = self.evaluator.evaluate(genome())
        second = self.evaluator.evaluate(genome())
        self.assertEqual(first, second)
        self.assertTrue(first["deterministic"])

    def test_genomas_distintos_puntuan_distinto(self):
        a = self.evaluator.evaluate(genome(0.1, 0.3, 0.2))["score"]
        b = self.evaluator.evaluate(genome(1.0, 0.9, 0.02))["score"]
        self.assertNotEqual(a, b)

    def test_rango_acotado(self):
        for temp in (0.1, 0.5, 1.2):
            for expl in (0.05, 0.5, 0.95):
                for mut in (0.01, 0.1, 0.5):
                    score = self.evaluator.evaluate(genome(temp, expl, mut))["score"]
                    self.assertGreaterEqual(score, MIN_SCORE)
                    self.assertLessEqual(score, MAX_SCORE)

    def test_capacidades_heredadas_aumentan_puntaje(self):
        base = self.evaluator.evaluate(genome())["score"]
        mejorado = self.evaluator.evaluate(genome(), capabilities=CAPABILITY_POOL)["score"]
        self.assertGreater(mejorado, base)

    def test_adquisicion_de_capacidades(self):
        planificadora = self.evaluator.evaluate(genome(0.3, 0.9, 0.1))
        self.assertIn("planificacion", planificadora["acquired"])
        cooperativa = self.evaluator.evaluate(genome(0.6, 0.25, 0.1))
        self.assertIn("cooperacion", cooperativa["acquired"])
        self.assertTrue(set(planificadora["acquired"]).issubset(CAPABILITY_POOL))

    def test_tareas_presentes(self):
        result = self.evaluator.evaluate(genome())
        self.assertEqual(set(result["tasks"]),
                         {"bandido", "estabilidad", "planificacion", "cooperacion"})
        for payload in result["tasks"].values():
            self.assertIn("score", payload)
            self.assertIn("detail", payload)


if __name__ == "__main__":
    unittest.main()
