"""Pruebas del puente MICELIO ↔ Freqtrade, sin red ni órdenes reales."""

import unittest

from micelio.market.freqtrade import (
    FreqtradeClient,
    FreqtradeSafetyError,
)


class ClienteFalso(FreqtradeClient):
    def __init__(self, config=None, whitelist=None):
        super().__init__("http://freqtrade.test", "micelio", "secret")
        self.remote_config = config or {
            "dry_run": True,
            "runmode": "dry_run",
            "state": "running",
            "force_entry_enable": True,
            "trading_mode": "spot",
            "short_allowed": False,
            "version": "test",
            "exchange": "binance",
        }
        self.whitelist = whitelist or ["BTC/USDT", "ETH/USDT"]
        self.calls = []

    def _request(self, path, method="GET", payload=None):
        self.calls.append((path, method, payload))
        if path == "/show_config":
            return self.remote_config
        if path == "/whitelist":
            return {"whitelist": self.whitelist}
        if path == "/forceenter":
            return {"trade_id": 17, "pair": payload["pair"]}
        if path == "/forceexit":
            return {"result": "exit queued"}
        if path == "/ping":
            return {"status": "pong"}
        if path == "/balance":
            return {"total": 10000}
        if path == "/status":
            return []
        if path == "/profit":
            return {"trade_count": 0}
        return {}


class FreqtradeBridgeTests(unittest.TestCase):
    def test_abre_solo_en_dry_run_y_par_autorizado(self):
        client = ClienteFalso()
        result = client.abrir("BTC/USDT", 50, "espora-alfa")
        self.assertEqual(result["trade_id"], 17)
        self.assertIn(
            ("/forceenter", "POST", {
                "pair": "BTC/USDT",
                "side": "long",
                "stakeamount": 50.0,
                "entry_tag": "espora-alfa",
            }),
            client.calls,
        )

    def test_bloquea_si_la_instancia_no_es_dry_run(self):
        config = ClienteFalso().remote_config
        config["dry_run"] = False
        client = ClienteFalso(config=config)
        with self.assertRaises(FreqtradeSafetyError):
            client.abrir("BTC/USDT", 50, "espora-alfa")
        self.assertFalse(any(path == "/forceenter" for path, _, _ in client.calls))

    def test_bloquea_si_el_motor_no_esta_running(self):
        config = ClienteFalso().remote_config
        config["state"] = "stopped"
        client = ClienteFalso(config=config)
        with self.assertRaises(FreqtradeSafetyError):
            client.abrir("BTC/USDT", 50, "espora-alfa")
        self.assertFalse(any(path == "/forceenter" for path, _, _ in client.calls))

    def test_bloquea_si_force_entry_no_esta_habilitado(self):
        config = ClienteFalso().remote_config
        config["force_entry_enable"] = False
        client = ClienteFalso(config=config)
        with self.assertRaises(FreqtradeSafetyError):
            client.abrir("BTC/USDT", 50, "espora-alfa")
        self.assertFalse(any(path == "/forceenter" for path, _, _ in client.calls))

    def test_bloquea_par_fuera_de_whitelist(self):
        client = ClienteFalso(whitelist=["ETH/USDT"])
        with self.assertRaises(FreqtradeSafetyError):
            client.abrir("BTC/USDT", 50, "espora-alfa")
        self.assertFalse(any(path == "/forceenter" for path, _, _ in client.calls))

    def test_bloquea_posicion_short_en_spot(self):
        client = ClienteFalso()
        with self.assertRaises(FreqtradeSafetyError):
            client.abrir("BTC/USDT", 50, "espora-alfa", side="short")

    def test_cierra_por_id_solo_en_dry_run(self):
        client = ClienteFalso()
        self.assertEqual(client.cerrar(17), {"result": "exit queued"})
        self.assertIn(("/forceexit", "POST", {"tradeid": "17"}), client.calls)

    def test_estado_consulta_motor_balance_posiciones_y_resultado(self):
        client = ClienteFalso()
        estado = client.estado()
        self.assertTrue(estado["conectado"])
        self.assertTrue(estado["dry_run"])
        self.assertEqual(estado["exchange"], "binance")
        self.assertEqual(estado["balance"]["total"], 10000)


if __name__ == "__main__":
    unittest.main()
