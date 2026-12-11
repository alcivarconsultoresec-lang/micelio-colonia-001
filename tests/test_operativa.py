"""Orden 2: proceso operativo persistente, continuo y observable."""

import json
import os
import shutil
import unittest

from micelio.spore.operativa import EsporaOperativa


class OperativaTests(unittest.TestCase):
    def setUp(self):
        self.raiz = os.path.join(".test-tmp", "operativa")
        shutil.rmtree(self.raiz, ignore_errors=True)
        os.makedirs(self.raiz, exist_ok=True)

    def test_ciclos_y_estado_persistente(self):
        op = EsporaOperativa(self.raiz)
        identidad = op.estado["identidad"]
        r = op.correr(ciclos=120)
        self.assertEqual(r["ciclos"], 120)
        estado = json.load(open(os.path.join(self.raiz, "estado.json"), encoding="utf-8"))
        self.assertEqual(estado["identidad"], identidad)
        self.assertEqual(estado["ciclo"], 120)
        self.assertFalse(estado["corriendo"])
        self.assertGreater(estado["acciones"], 0)
        self.assertTrue(estado["mision"])

    def test_reanudar_conserva_identidad_y_avanza(self):
        a = EsporaOperativa(self.raiz)
        identidad = a.estado["identidad"]
        a.correr(ciclos=50)
        b = EsporaOperativa(self.raiz)
        self.assertEqual(b.estado["identidad"], identidad)
        self.assertEqual(b.estado["ciclo"], 50)
        b.correr(ciclos=80)
        self.assertGreaterEqual(b.estado["ciclo"], 80)

    def test_stop_detiene_sin_perder_estado(self):
        os.makedirs(self.raiz, exist_ok=True)
        open(os.path.join(self.raiz, "STOP"), "w").write("stop")
        op = EsporaOperativa(self.raiz)
        r = op.correr(ciclos=100)
        self.assertEqual(r["motivo"], "STOP")

    def test_dashboard_refleja_estado_real(self):
        op = EsporaOperativa(self.raiz)
        op.correr(ciclos=60)
        texto = open(os.path.join(self.raiz, "tablero.html"), encoding="utf-8").read()
        self.assertIn("http-equiv=\"refresh\"", texto)
        self.assertIn(op.estado["identidad"], texto)
        self.assertIn("espora", texto)
        self.assertIn("detenida", texto)
        eventos = open(os.path.join(self.raiz, "eventos.jsonl"), encoding="utf-8").read()
        self.assertIn("ciclo", eventos)
