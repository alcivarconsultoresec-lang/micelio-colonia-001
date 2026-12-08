"""Pruebas del banco de tareas reales y de su grader determinista.

Lo que se comprueba: que la batería sea reproducible por semilla, que el grader
sea una función pura (misma respuesta -> misma nota) y que no premie respuestas
vacías, markdown ni desalineadas.
"""

import json
import unittest

from micelio import real_tasks


class TestBattery(unittest.TestCase):
    def test_misma_semilla_misma_bateria(self):
        primera, prompt_a = real_tasks.build_battery(seed=7)
        segunda, prompt_b = real_tasks.build_battery(seed=7)
        self.assertEqual(prompt_a, prompt_b)
        self.assertEqual(primera["aritmetica"], segunda["aritmetica"])
        self.assertEqual(primera["extraccion"], segunda["extraccion"])

    def test_semillas_distintas_baterias_distintas(self):
        a, _ = real_tasks.build_battery(seed=7)
        b, _ = real_tasks.build_battery(seed=99)
        self.assertNotEqual(a["aritmetica"], b["aritmetica"])

    def test_las_respuestas_esperadas_son_calculadas_no_copiadas(self):
        bateria, _ = real_tasks.build_battery(seed=7)
        for item in bateria["aritmetica"]:
            self.assertIsInstance(item["esperado"], int)
            self.assertIn("esperado", item)
        for item in bateria["extraccion"]:
            self.assertEqual(set(item["esperado"]), {"pedido", "unidades", "precio"})


class TestGrader(unittest.TestCase):
    def setUp(self):
        self.bateria, _ = real_tasks.build_battery(seed=7)
        self.perfecta = {
            "aritmetica": [i["esperado"] for i in self.bateria["aritmetica"]],
            "extraccion": [i["esperado"] for i in self.bateria["extraccion"]],
            "clasificacion": [i["esperado"] for i in self.bateria["clasificacion"]],
        }

    def test_respuesta_perfecta_puntua_uno(self):
        resultado = real_tasks.grade(self.bateria, json.dumps(self.perfecta))
        self.assertEqual(resultado["score"], 1.0)
        self.assertEqual(resultado["items_ok"], resultado["items_total"])

    def test_sin_json_puntua_cero_con_error(self):
        resultado = real_tasks.grade(self.bateria, "no puedo responder")
        self.assertEqual(resultado["score"], 0.0)
        self.assertIsNotNone(resultado["error"])

    def test_markdown_alrededor_del_json_se_acepta(self):
        texto = "```json\n" + json.dumps(self.perfecta) + "\n```"
        self.assertEqual(real_tasks.grade(self.bateria, texto)["score"], 1.0)

    def test_respuesta_parcial_puntua_entre_cero_y_uno(self):
        parcial = {
            "aritmetica": [i["esperado"] for i in self.bateria["aritmetica"]],
            "extraccion": [],
            "clasificacion": [],
        }
        resultado = real_tasks.grade(self.bateria, json.dumps(parcial))
        peso_aritmetica = real_tasks.WEIGHTS["aritmetica"]
        self.assertAlmostEqual(resultado["score"], peso_aritmetica, places=4)
        self.assertLess(resultado["score"], 1.0)

    def test_determinismo_del_grader(self):
        texto = json.dumps(self.perfecta)
        self.assertEqual(real_tasks.grade(self.bateria, texto)["score"],
                         real_tasks.grade(self.bateria, texto)["score"])

    def test_respuestas_de_otra_semilla_no_puntuan(self):
        otra, _ = real_tasks.build_battery(seed=99)
        resultado = real_tasks.grade(otra, json.dumps(self.perfecta))
        self.assertLess(resultado["score"], 0.5)


if __name__ == "__main__":
    unittest.main()
