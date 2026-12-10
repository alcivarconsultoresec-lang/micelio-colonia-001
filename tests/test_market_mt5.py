"""Entrega 1: adaptador MT5 de solo lectura, mock y CLI sanitizado."""

import json
import unittest

from micelio.market.mt5.adaptador import AdaptadorMT5, ErrorMT5
from micelio.market.mt5.cli import main as cli_main
from micelio.market.mt5.mock import ProveedorMock


class _ModuloQueFalla:
    TIMEFRAME_M1 = 1

    def initialize(self, ruta=None):
        return False

    def last_error(self):
        return (-10005, "IPC timeout")


class _ModuloQueConecta(_ModuloQueFalla):
    class _T:
        name = "FAKE"
        build = 1
        connected = True
        path = "fake://"
        trade_allowed = False

    class _A:
        login = 1
        server = "FAKE-DEMO"
        trade_mode = 0
        balance = 1000.0
        currency = "USD"
        leverage = 100

    def initialize(self, ruta=None):
        return True

    def terminal_info(self):
        return self._T()

    def account_info(self):
        return self._A()

    def symbols_get(self):
        return []

    def shutdown(self):
        return True


class MockTests(unittest.TestCase):
    def test_mock_terminal_y_cuenta_demo(self):
        p = ProveedorMock()
        self.assertTrue(p.terminal().conectado)
        self.assertEqual(p.cuenta().modo, "DEMO")
        self.assertFalse(p.terminal().permisos_trading)

    def test_mock_simbolos_deterministas(self):
        self.assertEqual([s.nombre for s in ProveedorMock(7).simbolos()],
                         [s.nombre for s in ProveedorMock(7).simbolos()])
        self.assertEqual(len(ProveedorMock().simbolos()), 3)

    def test_mock_tick_bid_menor_que_ask(self):
        t = ProveedorMock().tick("EURUSD")
        self.assertLess(t.bid, t.ask)
        with self.assertRaises(KeyError):
            ProveedorMock().tick("NOEXISTE")

    def test_mock_barras_coherentes(self):
        barras = ProveedorMock().barras("EURUSD", 20)
        self.assertEqual(len(barras), 20)
        for b in barras:
            self.assertLessEqual(b["low"], b["close"])
            self.assertGreaterEqual(b["high"], b["close"])

    def test_mock_no_permite_ordenes(self):
        with self.assertRaises(PermissionError):
            ProveedorMock().enviar_orden("BUY", 1.0)


class AdaptadorTests(unittest.TestCase):
    def test_sin_paquete_falla_con_mensaje_util(self):
        with self.assertRaises(ErrorMT5):
            AdaptadorMT5(modulo=None, deps="/ruta/inexistente").conectar()

    def test_initialize_fallido_reporta_ipc(self):
        adaptador = AdaptadorMT5(modulo=_ModuloQueFalla())
        with self.assertRaises(ErrorMT5) as ctx:
            adaptador.conectar()
        self.assertIn("IPC", str(ctx.exception))

    def test_conectado_lee_terminal_y_cuenta(self):
        adaptador = AdaptadorMT5(modulo=_ModuloQueConecta())
        adaptador.conectar()
        self.assertEqual(adaptador.terminal().nombre, "FAKE")
        self.assertEqual(adaptador.cuenta().modo, "DEMO")
        self.assertEqual(adaptador.simbolos(), [])

    def test_orden_siempre_rechazada(self):
        adaptador = AdaptadorMT5(modulo=_ModuloQueConecta())
        adaptador.conectar()
        with self.assertRaises(PermissionError):
            adaptador.enviar_orden("BUY", 1.0)
        with self.assertRaises(PermissionError):
            adaptador.enviar_orden()

    def test_estado_sanitizado_no_expone_secretos(self):
        adaptador = AdaptadorMT5(modulo=_ModuloQueConecta())
        adaptador.conectar()
        texto = json.dumps(adaptador.estado_sanitizado(), ensure_ascii=False).lower()
        for prohibido in ("password", "token", "secret", "authorization"):
            self.assertNotIn(prohibido, texto)


class CliTests(unittest.TestCase):
    def test_cli_mock_salida_json_y_exit_0(self):
        self.assertEqual(cli_main(["--mock"]), 0)
