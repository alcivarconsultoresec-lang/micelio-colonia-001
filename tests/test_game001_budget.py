"""Budget guard: B1 persistence, B2 finite validation, B3 atomic reserve."""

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
        self.ruta = os.path.join(self.raiz, "p.json")

    def test_unknown_balance_is_safe_mode(self):
        autorizado, motivo = Presupuesto(saldo=None).autorizar(0.01)
        self.assertFalse(autorizado)
        self.assertIn("modo seguro", motivo)

    def test_zero_balance_refuses(self):
        self.assertFalse(Presupuesto(saldo=0.0).autorizar(0.01)[0])

    def test_reserve_is_protected(self):
        p = Presupuesto(saldo=10.0, reserva=8.0)
        self.assertFalse(p.autorizar(3.0)[0])
        self.assertTrue(p.autorizar(1.0)[0])

    def test_b1_persisted_spending_survives_restart(self):
        p = Presupuesto(saldo=10.0, ruta=self.ruta)
        self.assertTrue(p.registrar(2.0, 2.0)["exito"])
        nuevo = Presupuesto(saldo=10.0, ruta=self.ruta)
        self.assertAlmostEqual(nuevo.gastado_sesion, 2.0)
        self.assertEqual(nuevo.estado()["llamadas"], 1)

    def test_b2_rejects_nan_inf_and_negative(self):
        for valor in (float("nan"), float("inf"), -1.0):
            with self.assertRaises(ValueError):
                Presupuesto(saldo=valor)
            with self.assertRaises(ValueError):
                Presupuesto(saldo=1.0).autorizar(valor)

    def test_b3_double_reservation_is_limited(self):
        p = Presupuesto(saldo=1.0, reserva=0.0)
        primero, _ = p.reservar(0.6)
        self.assertIsNotNone(primero)
        segundo, motivo = p.reservar(0.6)
        self.assertIsNone(segundo)
        self.assertIn("insuficiente", motivo)
        self.assertEqual(p.estado()["reservas_abiertas"], 1)

    def test_b3_settlement_requires_valid_reservation(self):
        p = Presupuesto(saldo=1.0)
        with self.assertRaises(ValueError):
            p.liquidar("inexistente", 0.1)
        identificador, _ = p.reservar(0.2)
        registro = p.liquidar(identificador, None)
        self.assertEqual(registro["cargo_conservador"], 0.2)
        with self.assertRaises(ValueError):
            p.liquidar(identificador, 0.2)

    def test_b3_reservation_releases_capacity(self):
        p = Presupuesto(saldo=1.0)
        i1, _ = p.reservar(0.5)
        p.liquidar(i1, 0.1)
        i2, _ = p.reservar(0.5)
        self.assertIsNotNone(i2)

    def test_limits_per_call_and_session(self):
        p = Presupuesto(saldo=100.0, max_por_llamada=1.0, max_por_sesion=2.0)
        self.assertFalse(p.autorizar(1.5)[0])
        p.registrar(1.0, 1.0)
        p.registrar(1.0, 1.0)
        self.assertFalse(p.autorizar(0.5)[0])

    def test_persistence_has_no_secrets(self):
        p = Presupuesto(saldo=5.0, ruta=self.ruta)
        p.registrar(0.1, 0.1)
        texto = open(self.ruta, encoding="utf-8").read()
        self.assertNotIn("sk-", texto)
        self.assertNotIn("Authorization", texto)
        self.assertEqual(json.loads(texto)["saldo"], 5.0)
