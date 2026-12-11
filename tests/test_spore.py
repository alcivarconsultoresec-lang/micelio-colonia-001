"""Primera espora: identidad persistente, aprendizaje solo en A y evidencia A/B."""

import json
import os
import shutil
import unittest

from micelio.spore.espora import Espora
from micelio.spore.experimento import ejecutar


class EsporaTests(unittest.TestCase):
    def setUp(self):
        self.raiz = os.path.join(".test-tmp", "spore")
        shutil.rmtree(self.raiz, ignore_errors=True)
        os.makedirs(self.raiz, exist_ok=True)

    def test_identidad_y_q_persisten(self):
        a = Espora(semilla=1)
        a.q = {"s0": {"WAIT": 0.5}}
        a.actualizaciones = 3
        ruta = os.path.join(self.raiz, "a.json")
        a.guardar(ruta)
        b = Espora.cargar(ruta)
        self.assertEqual(b.identidad, a.identidad)
        self.assertEqual(b.q, a.q)
        self.assertEqual(b.actualizaciones, 3)

    def test_control_congelado_no_actualiza(self):
        a = Espora(semilla=1, aprendizaje=True)
        b = Espora(semilla=1, aprendizaje=False)
        a.aprender("s0", "WAIT", 1.0, None, ("WAIT",), True)
        b.aprender("s0", "WAIT", 1.0, None, ("WAIT",), True)
        self.assertEqual(a.actualizaciones, 1)
        self.assertEqual(b.actualizaciones, 0)
        self.assertEqual(b.q.get("s0", {}).get("WAIT", 0.0), 0.0)

    def test_decision_solo_entre_legales(self):
        a = Espora(semilla=2, epsilon=1.0)
        for _ in range(20):
            accion, _ = a.decidir("s", ("WAIT", "CLOSE"))
            self.assertIn(accion, ("WAIT", "CLOSE"))

    def test_experimento_smoke_y_tablero(self):
        salida = os.path.join(self.raiz, "exp")
        r = ejecutar(entrenamientos=3, episodios=5, eval_semillas=3, salida=salida)
        self.assertIn("media_delta_a_menos_b", r)
        self.assertTrue(all(d["actualizaciones_b"] == 0 for d in r["detalle"]))
        self.assertTrue(any(d["actualizaciones_a"] > 0 for d in r["detalle"]))
        texto = open(os.path.join(salida, "tablero.html"), encoding="utf-8").read()
        self.assertIn("http-equiv=\"refresh\"", texto)
        self.assertTrue(os.path.exists(os.path.join(salida, "estado.json")))
        a = Espora.cargar(os.path.join(salida, "espora_a_1.json"))
        self.assertTrue(a.actualizaciones > 0)
