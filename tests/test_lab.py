"""Laboratorio general: checkpoints, reanudacion, perturbaciones y estadistica."""

import json
import os
import shutil
import unittest

from micelio.game001.environment import Bar
from micelio.lab import campana, estadistica, motor, perturbaciones, sujetos


class LabTests(unittest.TestCase):
    def setUp(self):
        self.raiz = os.path.join(".test-tmp", "lab")
        shutil.rmtree(self.raiz, ignore_errors=True)
        os.makedirs(self.raiz, exist_ok=True)
        self.barras = [Bar(100 + i, 101 + i, 99 + i, 100 + i, 1.0) for i in range(30)]

    def test_motor_ejecuta_y_reanuda_sin_duplicar(self):
        m = motor.Motor(self.raiz, "exp", {"semillas": [1]}, "cmd")
        r1 = m.ejecutar({"a": lambda: 1, "b": lambda: 2})
        self.assertEqual(r1["ejecutadas"], 2)
        r2 = m.ejecutar({"a": lambda: 1, "b": lambda: 2, "c": lambda: 3})
        self.assertEqual(r2["saltadas"], 2)
        self.assertEqual(r2["ejecutadas"], 1)
        ids = [json.loads(l)["id"] for l in open(m.ruta, encoding="utf-8")]
        self.assertEqual(len(ids), len(set(ids)))

    def test_motor_registra_fallos_sin_ocultarlos(self):
        m = motor.Motor(self.raiz, "exp2", {}, "cmd")
        def falla():
            raise ValueError("boom")
        r = m.ejecutar({"x": falla})
        self.assertEqual(r["ejecutadas"], 1)
        linea = json.loads(open(m.ruta, encoding="utf-8").readline())
        self.assertEqual(linea["estado"], "fallo")

    def test_motor_presupuesto_por_segundos(self):
        m = motor.Motor(self.raiz, "exp3", {}, "cmd")
        r = m.ejecutar({"a": lambda: 1, "b": lambda: 2}, limite_segundos=-1)
        self.assertEqual(r["motivo"], "presupuesto_agotado")
        self.assertEqual(r["ejecutadas"], 0)

    def test_perturbaciones_deterministas_y_distintas(self):
        for tipo in ("ruido", "huecos", "regimen_abrupto", "adversario"):
            self.assertEqual(perturbaciones.aplicar(self.barras, tipo, 3),
                             perturbaciones.aplicar(self.barras, tipo, 3))
        self.assertNotEqual(perturbaciones.aplicar(self.barras, "ruido", 3),
                            perturbaciones.aplicar(self.barras, "ruido", 4))
        with self.assertRaises(ValueError):
            perturbaciones.aplicar(self.barras, "config_corrupta")

    def test_estadistica_bootstrap_y_holm(self):
        difs = [1.0, 2.0, -0.5, 3.0, 0.0]
        r = estadistica.bootstrap_diferencias(difs)
        self.assertEqual(r["n"], 5)
        self.assertLessEqual(r["ic95"][0], r["media"])
        ajustados = estadistica.holm([0.01, 0.04, 0.03])
        self.assertEqual(len(ajustados), 3)
        self.assertTrue(ajustados[0] <= ajustados[1])

    def test_sujeto_evalua_controles_con_acciones_legales(self):
        s = sujetos.Game001Sujeto()
        from micelio.game001.qlearning import AgenteQ
        agente = AgenteQ(epsilon=0.0)
        for estrategia in ("wait", "aleatorio", "impulso"):
            r = s.evaluar(agente, "lateral", 3, estrategia)
            self.assertIn("equidad", r)
            self.assertGreaterEqual(r["operaciones"], 0)

    def test_campana_tiene_perfiles_y_estrategias(self):
        self.assertIn("pilot", campana.PERFILES)
        self.assertIn("full", campana.PERFILES)
        self.assertEqual(len(campana.ESTRATEGIAS), 4)

    def test_h5_fallo_no_cuenta_como_completado_y_reintenta(self):
        m = motor.Motor(self.raiz, "reintento", {}, "cmd")
        estado = {"falla": True}

        def tarea():
            if estado["falla"]:
                estado["falla"] = False
                raise ValueError("fallo temporal")
            return {"ok": True}

        m.ejecutar({"x": tarea})
        r = m.ejecutar({"x": tarea})
        self.assertEqual(r["ejecutadas"], 1)
        self.assertEqual(r["saltadas"], 0)
        self.assertEqual(r["estado_global"], "completo")

    def test_h6_manifiesto_incluye_codigo_y_estado(self):
        m = motor.Motor(self.raiz, "manifiesto", {"semillas": [1]}, "cmd")
        man = json.load(open(os.path.join(m.evidencia.raiz, "manifiesto.json"), encoding="utf-8"))
        for clave in ("rama", "dirty", "hashes_codigo", "python", "reproducible_desde_commit"):
            self.assertIn(clave, man)

    def test_h7_perturbaciones_respetan_ohlc(self):
        for tipo in ("ruido", "huecos", "regimen_abrupto", "adversario"):
            for b in perturbaciones.aplicar(self.barras, tipo, 5):
                self.assertGreaterEqual(b.high, max(b.open, b.close))
                self.assertLessEqual(b.low, min(b.open, b.close))
