"""Commit 2: the same engine with two data providers, no look-ahead."""
import math
import unittest

from micelio.game001 import Bar, Game001
from micelio.game001.execution import ExecutionModel
from micelio.game001.providers import (BarProvider, Tick, TickProvider,
                                       validate_ticks)


def _bars(*ohlc):
    return [Bar(o, h, l, c, 1.0) for (o, h, l, c) in ohlc]


def _play(game, saltos=100):
    rewards = []
    while not game.done and len(rewards) < saltos:
        acts = game.legal_actions()
        action = "OPEN_LONG" if "OPEN_LONG" in acts else (
            "CLOSE" if "CLOSE" in acts else "WAIT")
        _, reward, _, _ = game.step(action)
        rewards.append(reward)
    return rewards


class ProviderTests(unittest.TestCase):
    def test_same_engine_runs_full_episode_with_both_providers(self):
        barras = _bars(*[(100 + i, 101 + i, 99 + i, 100 + i) for i in range(20)])
        con_barras = Game001(provider=BarProvider(barras), episode_length=8, window=2)
        con_ticks = Game001(provider=TickProvider(barras), episode_length=8, window=2)
        self.assertTrue(_play(con_barras))
        self.assertTrue(_play(con_ticks))
        self.assertTrue(con_barras.done)
        self.assertTrue(con_ticks.done)

    def test_bars_fill_is_next_open(self):
        barras = _bars((100, 101, 99, 100), (105, 106, 104, 105), (105, 106, 104, 105))
        game = Game001(provider=BarProvider(barras), episode_length=2, window=1, fee=0.0)
        _, _, _, info = game.step("OPEN_LONG")
        self.assertEqual(info["execution_price"], 105.0)

    def test_ticks_fill_first_tick_strictly_after_decision(self):
        barras = _bars((100, 101, 99, 100), (105, 106, 104, 105), (105, 106, 104, 105))
        feed = TickProvider(barras, spread=0.2)
        game = Game001(provider=feed, episode_length=2, window=1, fee=0.0)
        corte = feed.close_time(0)
        esperado = next(t for t in feed.ticks if t.ts > corte)
        _, _, _, info = game.step("OPEN_LONG")
        self.assertGreater(esperado.ts, corte)
        self.assertAlmostEqual(info["execution_price"], esperado.ask, places=9)

    def test_bid_ask_sides_for_long_and_short(self):
        barras = _bars(*[(100 + i, 101 + i, 99 + i, 100 + i) for i in range(10)])
        feed = TickProvider(barras, spread=0.2)
        largo = Game001(provider=feed, episode_length=4, window=1, fee=0.0)
        _, _, _, info = largo.step("OPEN_LONG")
        tick_entrada = next(t for t in feed.ticks if t.ts > feed.close_time(0))
        self.assertAlmostEqual(info["execution_price"], tick_entrada.ask, places=9)
        _, _, _, info = largo.step("CLOSE")
        tick_salida = next(t for t in feed.ticks if t.ts > feed.close_time(1))
        self.assertAlmostEqual(info["execution_price"], tick_salida.bid, places=9)

        feed2 = TickProvider(barras, spread=0.2)
        corto = Game001(provider=feed2, episode_length=4, window=1, fee=0.0)
        _, _, _, info = corto.step("OPEN_SHORT")
        self.assertAlmostEqual(info["execution_price"], tick_entrada.bid, places=9)
        _, _, _, info = corto.step("CLOSE")
        self.assertAlmostEqual(info["execution_price"], tick_salida.ask, places=9)

    def test_spread_not_duplicated_and_fee_explicit(self):
        barras = _bars(*[(100 + i, 101 + i, 99 + i, 100 + i) for i in range(10)])
        feed = TickProvider(barras, spread=0.2)
        game = Game001(provider=feed, episode_length=4, window=1, fee=0.25)
        game.step("OPEN_LONG")
        _, _, _, info = game.step("CLOSE")
        trade = info["closed_trade"]
        self.assertAlmostEqual(trade["net"], trade["gross"] - 0.5, places=9)
        entrada = next(t for t in feed.ticks if t.ts > feed.close_time(0)).ask
        salida = next(t for t in feed.ticks if t.ts > feed.close_time(1)).bid
        self.assertAlmostEqual(trade["gross"], salida - entrada, places=9)

    def test_invalid_tick_feeds_are_rejected(self):
        with self.assertRaises(ValueError):
            validate_ticks([Tick(2.0, 1.0, 1.1), Tick(1.0, 1.0, 1.1)])
        with self.assertRaises(ValueError):
            validate_ticks([Tick(1.0, 1.2, 1.1)])
        with self.assertRaises(ValueError):
            validate_ticks([Tick(1.0, 0.0, 1.1)])
        with self.assertRaises(ValueError):
            validate_ticks([Tick(float("nan"), 1.0, 1.1)])

    def test_reward_invariant_holds_with_both_providers(self):
        barras = _bars(*[(100 + (i % 3), 101 + i, 99 + i, 100 + (i % 2)) for i in range(30)])
        for proveedor in (BarProvider(barras), TickProvider(barras)):
            game = Game001(provider=proveedor, episode_length=12, window=2, fee=0.05)
            initial = game.initial_cash
            rewards = _play(game)
            self.assertTrue(math.isclose(sum(rewards), game.equity() - initial,
                                         rel_tol=1e-12, abs_tol=1e-8))

    def test_terminal_liquidation_with_both_providers(self):
        barras = _bars(*[(100 + i, 101 + i, 99 + i, 100 + i) for i in range(12)])
        for proveedor in (BarProvider(barras), TickProvider(barras)):
            game = Game001(provider=proveedor, episode_length=3, window=1, fee=0.1)
            game.step("OPEN_LONG")
            game.step("WAIT")
            _, _, done, info = game.step("WAIT")
            self.assertTrue(done)
            self.assertIsNone(game.position)
            self.assertIn("terminal_liquidation", info)

    def test_providers_are_deterministic(self):
        self.assertEqual(BarProvider.synthetic(7, 12).bars, BarProvider.synthetic(7, 12).bars)
        barras = _bars(*[(100 + i, 101 + i, 99 + i, 100 + i) for i in range(12)])
        self.assertEqual(TickProvider(barras).ticks, TickProvider(barras).ticks)

    def test_marks_respect_side_in_tick_provider(self):
        barras = _bars(*[(100 + i, 101 + i, 99 + i, 100 + i) for i in range(10)])
        feed = TickProvider(barras, spread=0.4)
        tick = feed.ticks[3 * 2 + 2]
        self.assertAlmostEqual(feed.mark(2, 1), tick.bid, places=9)
        self.assertAlmostEqual(feed.mark(2, -1), tick.ask, places=9)


if __name__ == "__main__":
    unittest.main()
