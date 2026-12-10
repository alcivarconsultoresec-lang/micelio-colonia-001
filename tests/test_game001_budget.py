"""Budget guard: zero balance, unknown balance and offline-safe mode."""

import json
import os
import shutil
import unittest

from micelio.game001.budget import Presupuesto


class BudgetTests(unittest.TestCase):
    def setUp(self):
        self.raiz = os.path.join(".test-tmp", "budget")
        shutil.rmtree(self.raiz, ignore_errors=True)
        os.makedirs(self.raiz, exist_ok=True)

    def test_unknown_balance_is_safe_mode(self):
        p = Presupuesto(saldo=None)
        autorizado, motivo = p.autorizar(0.01)
        self.assertFalse(autorizado)
        self.assertIn("modo seguro", motivo)

    def test_zero_balance_refuses_paid_call(self):
        autorizado, motivo = Presupuesto(saldo=0.0).autorizar(0.01)
        self.assertFalse(autorizado)
        self.assertIn("insuficiente", motivo)

    def test_reserve_is_protected(self):
        p = Presupuesto(saldo=10.0, reserva=8.0)
        self.assertFalse(p.autorizar(3.0)[0])
        self.assertTrue(p.autorizar(1.0)[0])

    def test_authorized_call_reduces_available(self):
        p = Presupuesto(saldo=10.0, reserva=2.0)
        self.assertTrue(p.autorizar(1.5)[0])
        p.registrar(1.5, coste_real=1.2)
        self.assertAlmostEqual(p.disponible(), 10.0 - 2.0 - 1.2)

    def test_unknown_real_cost_uses_conservative_estimate(self):
        p = Presupuesto(saldo=10.0)
        p.registrar(2.0, coste_real=None)
        self.assertEqual(p.llamadas[0]["cargo_conservador"], 2.0)
        self.assertIsNone(p.llamadas[0]["coste_real"])

    def test_per_call_and_session_limits(self):
        p = Presupuesto(saldo=100.0, max_por_llamada=1.0, max_por_sesion=2.0)
        self.assertFalse(p.autorizar(1.5)[0])
        self.assertTrue(p.autorizar(1.0)[0])
        p.registrar(1.0, 1.0)
        p.registrar(1.0, 1.0)
        self.assertFalse(p.autorizar(0.5)[0])

    def test_persistence_contains_no_secret(self):
        ruta = os.path.join(self.raiz, "presupuesto.json")
        p = Presupuesto(saldo=5.0, ruta=ruta)
        p.registrar(0.1, 0.1)
        texto = open(ruta, encoding="utf-8").read()
        self.assertNotIn("sk-", texto)
        self.assertNotIn("Authorization", texto)
        datos = json.loads(texto)
        self.assertEqual(datos["saldo"], 5.0)

    def test_state_reports_confirmed_or_not(self):
        self.assertFalse(Presupuesto(saldo=None).estado()["saldo_confirmado"])
        self.assertTrue(Presupuesto(saldo=1.0).estado()["saldo_confirmado"])
