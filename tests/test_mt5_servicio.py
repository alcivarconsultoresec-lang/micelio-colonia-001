"""Servicio visible: decisiones, persistencia, tablero y modo real bloqueado."""

import json
import os
import shutil
import unittest

from micelio.market.mt5.servicio import AgenteDecision, ejecutar


class ServicioTests(unittest.TestCase):
    def setUp(self):
        self.raiz = os.path.join(".test-tmp", "mt5-servicio")
        shutil.rmtree(self.raiz, ignore_errors=True)
        os.makedirs(self.raiz, exist_ok=True)

    def test_agente_decide_buy_sell_wait_con_razon(self):
        a = AgenteDecision(ventana=3, umbral=0.0001)
        a.observar(1.0); a.observar(1.001); a.observar(1.002); d = a.observar(1.003)
        self.assertEqual(d["decision"], "BUY")
        self.assertIn("cambio=", d["razon"])
        b = AgenteDecision(ventana=3, umbral=0.0001)
        for p in (1.003, 1.002, 1.001, 1.000):
            d = b.observar(p)
        self.assertEqual(d["decision"], "SELL")

    def test_mock_persiste_tablero_y_decisiones(self):
        r = ejecutar("mock", "EURUSD", ticks=30, salida=self.raiz)
        self.assertEqual(r["filas"], 30)
        lineas = open(os.path.join(self.raiz, "observaciones.jsonl"), encoding="utf-8").read().splitlines()
        self.assertEqual(len(lineas), 30)
        for linea in lineas:
            fila = json.loads(linea)
            self.assertIn(fila["decision"], ("BUY", "SELL", "WAIT"))
            self.assertTrue(fila["mock"])
        texto = open(os.path.join(self.raiz, "tablero.html"), encoding="utf-8").read()
        self.assertIn("BUY", texto)
        self.assertIn("MOCK", texto)

    def test_reanudar_no_borra_historial(self):
        ejecutar("mock", "EURUSD", ticks=10, salida=self.raiz)
        ejecutar("mock", "EURUSD", ticks=10, salida=self.raiz)
        lineas = open(os.path.join(self.raiz, "observaciones.jsonl"), encoding="utf-8").read().splitlines()
        self.assertEqual(len(lineas), 20)

    def test_stop_ordenado(self):
        open(os.path.join(self.raiz, "STOP"), "w").write("stop")
        r = ejecutar("mock", "EURUSD", ticks=50, salida=self.raiz)
        self.assertLess(r["filas"], 50)
        os.remove(os.path.join(self.raiz, "STOP"))

    def test_modo_mt5_sin_terminal_reporta_bloqueo_sin_simular(self):
        r = ejecutar("mt5", "EURUSD", ticks=5, salida=os.path.join(self.raiz, "real"),
                     deps="/ruta/inexistente")
        self.assertIn("bloqueo", r)
        self.assertFalse(r["estado"]["conectado"])
        self.assertEqual(r["filas"], 0)
