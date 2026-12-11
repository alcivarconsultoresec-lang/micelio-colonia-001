"""Orden 8: fabrica, ciclo de vida, herencia selectiva y limites."""

import json
import os
import shutil
import unittest

from micelio.colonias.fabrica import Fabrica, expansion
from micelio.colonias.colonia import Colonia, REDUCIR


class FabricaTests(unittest.TestCase):
    def setUp(self):
        self.raiz = os.path.join(".test-tmp", "fabrica")
        shutil.rmtree(self.raiz, ignore_errors=True)
        os.makedirs(self.raiz, exist_ok=True)
        self.colonia = Colonia(self.raiz, "cf")
        e = self.colonia.incorporar("progenitora", "exploradora", "explorar")
        e.registro.adquirir("reducir_estado", "d", "percepcion", "x", REDUCIR,
                            [{"entrada": [0.1, 0.2, 0.3, 0.4],
                              "esperado": [0.3, 0.4]}])
        e.estado["historial_aprendizaje"] = [{"privado": True}]
        e.guardar()
        self.fabrica = Fabrica(self.colonia)

    def test_nacimiento_heredado_sin_memoria_privada(self):
        r = self.fabrica.crear("hija", "analista", "analizar", ["tarea"],
                              progenitor="progenitora",
                              capacidades_heredar=["reducir_estado"],
                              motivo="diversidad")
        self.assertTrue(r["creada"])
        hija = self.colonia.miembros["hija"]
        self.assertIn("reducir_estado", hija.registro.datos["capacidades"])
        self.assertEqual(hija.estado.get("historial_aprendizaje", []), [])
        self.assertNotEqual(hija.identidad, "progenitora")

    def test_ciclo_vida_suspension_recuperacion_y_retiro(self):
        self.fabrica.crear("hija", "analista", "analizar", ["t"])
        r = self.fabrica.suspender("hija")
        self.assertEqual(r["estado"], "suspendida")
        r = self.fabrica.reanudar("hija")
        self.assertEqual(r["estado"], "activa")
        r = self.fabrica.retirar("hija")
        self.assertEqual(r["estado"], "retirada")
        self.assertIn("hija", self.colonia.miembros)

    def test_limites_de_recursos_bloquean_nacimientos(self):
        f = Fabrica(self.colonia, {"max_activas": 1})
        f.crear("h1", "analista", "m", ["t"])
        r = f.crear("h2", "analista", "m", ["t"])
        self.assertFalse(r["creada"])
        f2 = Fabrica(self.colonia, {"presupuesto": self.colonia.estado["recursos"]["usado"]})
        r2 = f2.crear("h3", "analista", "m", ["t"])
        self.assertFalse(r2["creada"])

    def test_expansion_real_2_a_4(self):
        r = expansion(os.path.join(self.raiz, "exp"))
        self.assertEqual(r["expansion_4"]["poblacion_total"], 4)
        self.assertEqual(r["expansion_4"]["nacimientos"], 2)
        self.assertGreaterEqual(r["expansion_4"]["capacidades_heredadas"], 1)
        self.assertEqual(r["expansion_4"]["retiros"], 1)
        self.assertIn("comparacion", r)
