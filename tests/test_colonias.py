"""Orden 6: dos identidades, comunicacion y mision colectiva verificable."""

import json
import os
import shutil
import unittest

from micelio.colonias.sistema import Comunicacion, Espora, mision_colectiva


class ColoniasTests(unittest.TestCase):
    def setUp(self):
        self.raiz = os.path.join(".test-tmp", "colonias")
        shutil.rmtree(self.raiz, ignore_errors=True)
        os.makedirs(self.raiz, exist_ok=True)

    def test_identidades_independientes_y_persistentes(self):
        a = Espora(os.path.join(self.raiz, "a"), "espora-a", "exploradora", "x")
        b = Espora(os.path.join(self.raiz, "b"), "espora-b", "constructora", "y")
        self.assertNotEqual(a.identidad, b.identidad)
        a.guardar(); b.guardar()
        a2 = Espora(os.path.join(self.raiz, "a"), "otro", "exploradora", "x")
        self.assertEqual(a2.identidad, "espora-a")
        self.assertNotEqual(a2.estado, b.estado)

    def test_comunicacion_estructurada_y_entrega(self):
        c = Comunicacion(os.path.join(self.raiz, "mensajes.jsonl"))
        m = c.enviar("a", "b", "problema", {"x": 1}, "solicitar ayuda")
        self.assertTrue(m["id"])
        self.assertEqual(m["estado"], "entregado")
        pend = c.pendientes("b")
        self.assertEqual(len(pend), 1)
        self.assertEqual(c.pendientes("b"), [])
        c.responder(m["id"], {"ok": True})
        self.assertEqual(c.todos()[0]["estado"], "respondido")

    def test_mision_colectiva_transfiere_y_mide(self):
        r = mision_colectiva(self.raiz, episodios_exploracion=1)
        self.assertNotEqual(r["identidades"]["exploradora"],
                            r["identidades"]["constructora"])
        self.assertGreaterEqual(len(r["mensajes"]), 2)
        t = r["transferencia"]
        self.assertTrue(t["validada_en_destino"])
        self.assertIn("antes", t)
        self.assertIn("despues", t)
        texto = open(os.path.join(self.raiz, "tablero.html"), encoding="utf-8").read()
        self.assertIn("DOS ESPORAS", texto)
        self.assertIn(r["identidades"]["exploradora"], texto)
        self.assertTrue(os.path.exists(os.path.join(self.raiz, "espora_1", "estado.json")))
        self.assertTrue(os.path.exists(os.path.join(self.raiz, "espora_2", "estado.json")))
