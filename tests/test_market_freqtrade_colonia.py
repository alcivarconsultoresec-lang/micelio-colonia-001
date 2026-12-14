"""Pruebas del bucle de aprendizaje real contra la API simulada de Freqtrade."""

import tempfile
import unittest

from micelio.market.freqtrade import FreqtradeClient
from micelio.market.freqtrade_colonia import EsporaFreqtrade, extraer_trades


class MotorFalso(FreqtradeClient):
    def __init__(self):
        super().__init__("http://freqtrade.test", "micelio", "secret")
        self.open_trades = []
        self.history = []
        self.orders = []

    def _exigir_simulacion(self):
        return {
            "dry_run": True, "runmode": "dry_run", "state": "running",
            "force_entry_enable": True, "trading_mode": "spot",
            "short_allowed": False,
        }

    def _request(self, path, method="GET", payload=None):
        if path == "/whitelist":
            return {"whitelist": ["BTC/USDT", "ETH/USDT"]}
        if path == "/status":
            return list(self.open_trades)
        if path == "/trades":
            return {"trades": list(self.history), "trades_count": len(self.history)}
        if path == "/forceenter":
            self.orders.append(("enter", payload))
            trade = {
                "trade_id": 41, "pair": payload["pair"],
                "enter_tag": payload["entry_tag"], "is_open": True,
            }
            self.open_trades.append(trade)
            return {"trade_id": 41}
        if path == "/forceexit":
            self.orders.append(("exit", payload))
            trade_id = int(payload["tradeid"])
            trade = next(t for t in self.open_trades if t["trade_id"] == trade_id)
            self.open_trades.remove(trade)
            self.history.append({
                **trade, "is_open": False, "profit_abs": 1.75,
            })
            return {"result": "exit queued"}
        raise AssertionError(path)


class ColoniaFreqtradeTests(unittest.TestCase):
    def test_normaliza_historial_freqtrade(self):
        self.assertEqual(extraer_trades({"trades": [{"id": 1}]}), [{"id": 1}])
        self.assertEqual(extraer_trades([{"id": 2}]), [{"id": 2}])
        self.assertEqual(extraer_trades({"trades": None}), [])

    def test_espora_envia_entrada_long_a_motor_y_no_abre_short(self):
        with tempfile.TemporaryDirectory() as tmp:
            client = MotorFalso()
            spore = EsporaFreqtrade("alfa", "BTC/USDT", "BTCUSDT",
                                    state_dir=tmp, epsilon=0.0)
            bid, ask = 100.0, 100.01
            state = spore.state(bid, ask)
            spore.q[state] = {"WAIT": -1.0, "BUY": 2.0, "CLOSE": -1.0}
            result = spore.step(client, bid, ask)
            self.assertEqual(result["action"], "BUY")
            self.assertEqual(client.orders[0][0], "enter")
            self.assertEqual(client.orders[0][1]["side"], "long")
            self.assertEqual(client.orders[0][1]["pair"], "BTC/USDT")
            self.assertEqual(client.orders[0][1]["entry_tag"], "micelio-alfa")

    def test_cierre_freqtrade_devuelve_profit_abs_y_actualiza_q(self):
        with tempfile.TemporaryDirectory() as tmp:
            client = MotorFalso()
            spore = EsporaFreqtrade("alfa", "BTC/USDT", "BTCUSDT",
                                    state_dir=tmp, epsilon=0.0)
            spore.pending_state = "warming|normal"
            spore.pending_exit_state = "warming|normal"
            spore.pending_trade_id = 41
            client.open_trades = [{
                "trade_id": 41, "pair": "BTC/USDT",
                "enter_tag": "micelio-alfa", "is_open": True,
            }]
            spore.q["warming|normal"] = {"WAIT": -1.0, "BUY": -1.0, "CLOSE": 2.0}
            result = spore.step(client, 100.0, 100.01)
            self.assertEqual(result["action"], "CLOSE")
            self.assertEqual(client.orders[-1][0], "exit")
            # El siguiente ciclo lee el trade cerrado desde Freqtrade y aprende.
            spore._learn_closed_trades(client)
            self.assertEqual(spore.updates, 2)
            self.assertAlmostEqual(spore.last_reward, 1.75)
            self.assertAlmostEqual(spore.q["warming|normal"]["CLOSE"], 1.975)
            self.assertAlmostEqual(spore.q["warming|normal"]["BUY"], -0.99)
            self.assertIn("41", spore.seen_trade_ids)
            self.assertIsNone(spore.pending_state)
            self.assertIsNone(spore.pending_exit_state)

    def test_no_repite_cierre_mientras_freqtrade_tiene_orden_pendiente(self):
        with tempfile.TemporaryDirectory() as tmp:
            client = MotorFalso()
            spore = EsporaFreqtrade("alfa", "BTC/USDT", "BTCUSDT",
                                    state_dir=tmp, epsilon=0.0)
            spore.q["warming|normal"] = {
                "WAIT": -1.0, "BUY": -1.0, "CLOSE": 100.0,
            }
            client.open_trades = [{
                "trade_id": 42, "pair": "BTC/USDT",
                "enter_tag": "micelio-alfa", "is_open": True,
                "has_open_orders": True,
            }]
            result = spore.step(client, 100.0, 100.01)
            self.assertEqual(result["action"], "WAIT")
            self.assertFalse(any(kind == "exit" for kind, _ in client.orders))

    def test_ignora_trades_de_otra_espora(self):
        with tempfile.TemporaryDirectory() as tmp:
            client = MotorFalso()
            spore = EsporaFreqtrade("alfa", "BTC/USDT", "BTCUSDT", state_dir=tmp)
            client.history = [{
                "trade_id": 99, "pair": "BTC/USDT",
                "enter_tag": "micelio-beta", "is_open": False, "profit_abs": 9.0,
            }]
            spore._learn_closed_trades(client)
            self.assertEqual(spore.updates, 0)
            self.assertFalse(spore.seen_trade_ids)


if __name__ == "__main__":
    unittest.main()
