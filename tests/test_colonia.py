"""Orden 7: colonia persistente, reparto y capacidad colectiva."""

import json
import os
import shutil
import unittest

from micelio.colonias.colonia import Colonia, mision_colonial


class ColoniaTests(unittest.TestCase):
    def setUp(self):
        self.raiz = os.path.join(".test-tmp", "colonia")
        shutil.rmtree(self.raiz, ignore_errors=True)
        os.makedirs(self.raiz, exist_ok=True)

    def test_colonia_persistente_con_integrantes(self):
        c = Colonia(self.raiz, "coloniatest")
        ident = c.estado["id"]
        c.incorporar("e1", "exploradora", "explorar")
        c.incorporar("e2", "constructora", "construir")
        c.guardar()
        c2 = Colonia(self.raiz, "otro")
        self.assertEqual(c2.estado["id"], ident)
        self.assertEqual(c2.estado["integrantes"], ["e1", "e2"])
        self.assertIn("e1", c2.miembros)

    def test_asignacion_por_capacidad_y_presupuesto(self):
        c = Colonia(self.raiz, "c2")
        c.incorporar("e1", "exploradora", "explorar")
        t = c.proponer_tarea("medir", "regla_angulo", 10, "e1")
        self.assertFalse(c.asignar(t["id"], "e1", "sin capacidad")["asignada"])
        c.miembros["e1"].registro.adquirir(
            "regla_angulo", "d", "navegacion", "p",
            "def aplicar(entrada):\n    return 1\n",
            [{"entrada": 1, "esperado": 1}])
        r = c.asignar(t["id"], "e1", "tiene capacidad")
        self.assertTrue(r["asignada"])
        t2 = c.proponer_tarea("costosa", None, 500, "e1")
        self.assertFalse(c.asignar(t2["id"], "e1", "x")["asignada"])

    def test_mision_colonial_supera_individual(self):
        r = mision_colonial(self.raiz)
        self.assertGreater(len(r["integrantes"]), 1)
        self.assertTrue(r["capacidad_colectiva"]["validada"])
        self.assertTrue(r["comparacion"]["cooperacion_util"])
        self.assertGreater(r["comparacion"]["cooperativo"],
                           r["comparacion"]["individual_mejor"])
        self.assertEqual(len(r["linaje"]), 3)
        texto = open(os.path.join(self.raiz, "tablero.html"), encoding="utf-8").read()
        self.assertIn("COLONIA", texto)
        self.assertIn("politica_colectiva_v1", texto)
