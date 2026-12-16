"""Validación del experimento multi-semilla de cooperación autónoma."""
import json
import os
import tempfile
import unittest

from micelio.habitat.experimento_cooperacion import generar_casos, ejecutar


class ExperimentoCooperacionTests(unittest.TestCase):
    def test_generador_es_reproducible_y_balanceado(self):
        a = generar_casos(semillas=7, casos_por_semilla=3)
        b = generar_casos(semillas=7, casos_por_semilla=3)
        self.assertEqual(a, b)
        self.assertEqual(len(a), 21)
        etiquetas = {x["esperado"]["etiqueta"] for x in a}
        self.assertEqual(etiquetas, {
            "etiqueta:factura", "etiqueta:pedido", "etiqueta:incidencia"
        })
        self.assertEqual({x["semilla"] for x in a}, set(range(7)))

    def test_experimento_compara_y_retiene_en_todas_las_semillas(self):
        with tempfile.TemporaryDirectory() as tmp:
            registro = ejecutar(tmp, semillas=4, casos_por_semilla=3)
            self.assertEqual(registro["veredicto"],
                             "cooperacion_consistente_en_banco_sintetico")
            self.assertEqual(registro["cumplidas"], registro["total_condiciones"])
            evaluacion = registro["evaluacion"]
            self.assertEqual(evaluacion["n"], 12)
            self.assertTrue(evaluacion["oraculo_independiente"])
            self.assertEqual(evaluacion["cooperativo"]["calidad"], 1.0)
            self.assertEqual(evaluacion["baseline"]["calidad"], 0.0)
            self.assertEqual(evaluacion["individual"]["calidad"], 0.0)
            self.assertEqual(evaluacion["retencion"]["calidad"], 1.0)
            self.assertEqual(len(evaluacion["por_semilla"]), 4)
            self.assertTrue(all(x["mejora_vs_baseline"]
                                and x["mejora_vs_individual"]
                                and x["retencion"]
                                for x in evaluacion["por_semilla"]))
            self.assertTrue(os.path.isfile(os.path.join(tmp, "resultado.json")))
            with open(os.path.join(tmp, "resultado.json"), encoding="utf-8") as handle:
                persistido = json.load(handle)
            self.assertEqual(persistido["hash_banco"], registro["hash_banco"])
            dashboard = os.path.join(tmp, "observatorio.html")
            self.assertTrue(os.path.isfile(dashboard))
            with open(dashboard, encoding="utf-8") as handle:
                html = handle.read()
            self.assertIn("Cooperación autónoma entre colonias", html)
            self.assertIn("12 casos / 4 semillas", html)
            self.assertIn("calidad coop./base", html)


if __name__ == "__main__":
    unittest.main()
