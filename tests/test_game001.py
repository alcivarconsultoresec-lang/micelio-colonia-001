"""Contract tests for GAME-001A.1 (integrity of the environment)."""
import json
import math
import subprocess
import sys
import unittest

from micelio.game001 import Bar, Game001, synthetic_bars


def _bars(*ohlc):
    return [Bar(o, h, l, c, 1.0) for (o, h, l, c) in ohlc]


class Game001Tests(unittest.TestCase):
    def test_synthetic_world_is_reproducible(self):
        self.assertEqual(synthetic_bars(41, 20), synthetic_bars(41, 20))
        self.assertNotEqual(synthetic_bars(41, 20), synthetic_bars(42, 20))

    def test_observation_does_not_expose_future_bars(self):
        game = Game001(seed=3, episode_length=8, window=4)
        observation = game.reset(seed=3)
        self.assertEqual(len(observation["bars"]), 4)
        self.assertEqual(observation["bar_index"], 3)
        self.assertEqual(set(observation["actions"]), {"OPEN_LONG", "OPEN_SHORT", "WAIT"})

    def test_legal_actions_mask(self):
        game = Game001(seed=3, episode_length=6, window=2)
        game.reset(seed=3)
        self.assertEqual(set(game.legal_actions()), {"OPEN_LONG", "OPEN_SHORT", "WAIT"})
        game.step("OPEN_LONG")
        self.assertEqual(set(game.legal_actions()), {"CLOSE", "WAIT"})
        game.step("CLOSE")
        self.assertEqual(set(game.legal_actions()), {"OPEN_LONG", "OPEN_SHORT", "WAIT"})

    def test_execution_is_next_open_not_intrabar(self):
        # Decision at bar 0 (open 100); bar 1 opens at 100 with a huge wick.
        bars = _bars((100, 101, 99, 100), (100, 200, 50, 150), (150, 151, 149, 150))
        game = Game001(bars, episode_length=2, window=1, fee=0.0)
        game.reset()
        _, reward, done, info = game.step("OPEN_LONG")
        self.assertEqual(info["execution_price"], 100.0)
        self.assertAlmostEqual(reward, 50.0, places=9)  # marked at close 150
        self.assertFalse(done)
        _, reward, done, info = game.step("WAIT")  # terminal liquidation at close 150
        self.assertTrue(done)
        self.assertAlmostEqual(info["terminal_liquidation"]["exit"], 150.0, places=9)
        self.assertAlmostEqual(reward, 0.0, places=9)

    def test_reward_equals_equity_delta(self):
        game = Game001(seed=11, episode_length=40, window=4, fee=0.02)
        game.reset()
        initial = game.initial_cash
        rewards = []
        while not game.done:
            actions = game.legal_actions()
            action = "OPEN_LONG" if "OPEN_LONG" in actions else (
                "CLOSE" if "CLOSE" in actions else "WAIT")
            _, reward, _, _ = game.step(action)
            rewards.append(reward)
        self.assertTrue(math.isclose(sum(rewards), game.equity() - initial,
                                     rel_tol=1e-12, abs_tol=1e-9))

    def test_equity_continuity_at_close(self):
        bars = _bars((100, 101, 99, 100), (101, 102, 100, 101), (102, 103, 101, 102),
                     (103, 104, 102, 103))
        game = Game001(bars, episode_length=3, window=1, fee=0.25)
        game.step("OPEN_LONG")
        execution = bars[1].open  # close will execute at open of bar 2? see below
        # After the first step, index=1; a CLOSE executes at open of bar 2.
        execution = bars[2].open
        value_before = game.equity(mark=execution)
        _, _, _, info = game.step("CLOSE")
        self.assertAlmostEqual(info["cash"], value_before, places=9)

    def test_terminal_liquidation_pays_exit_fee(self):
        game = Game001(seed=8, episode_length=2, window=1, fee=1.0)
        game.step("OPEN_LONG")
        _, _, done, info = game.step("WAIT")
        self.assertTrue(done)
        self.assertIsNone(game.position)
        self.assertIn("terminal_liquidation", info)
        trade = info["terminal_liquidation"]
        self.assertAlmostEqual(trade["net"], trade["gross"] - 2.0, places=9)

    def test_opening_forbidden_on_last_decision_point(self):
        game = Game001(seed=2, episode_length=2, window=1)
        game.step("OPEN_LONG")
        game.step("WAIT")  # reaches end, position liquidated
        self.assertTrue(game.done)
        with self.assertRaises(RuntimeError):
            game.step("WAIT")

    def test_open_illegal_when_no_room_for_action_close(self):
        # window=1, episode_length=2: at index 0, index+2=2 <= end=2 -> legal.
        # After one WAIT, index=1; index+2=3 > end=2 -> open illegal.
        game = Game001(seed=4, episode_length=2, window=1)
        game.reset(seed=4)
        game.step("WAIT")
        self.assertEqual(game.legal_actions(), ("WAIT",))
        with self.assertRaises(ValueError):
            game.step("OPEN_LONG")

    def test_hold_action_removed(self):
        game = Game001(seed=1, episode_length=4, window=1)
        with self.assertRaises(ValueError):
            game.step("HOLD")

    def test_invalid_position_actions_rejected(self):
        game = Game001(seed=2, episode_length=4, window=1)
        with self.assertRaises(ValueError):
            game.step("CLOSE")
        game.step("OPEN_LONG")
        with self.assertRaises(ValueError):
            game.step("OPEN_SHORT")
        game.step("CLOSE")
        with self.assertRaises(ValueError):
            game.step("CLOSE")

    def test_reproducible_across_processes(self):
        code = (
            "import json; from micelio.game001 import Game001\n"
            "g = Game001(seed=5, episode_length=12, window=2)\n"
            "g.reset(seed=5); rows = []\n"
            "while not g.done:\n"
            "    acts = g.legal_actions()\n"
            "    a = 'OPEN_LONG' if 'OPEN_LONG' in acts else ('CLOSE' if 'CLOSE' in acts else 'WAIT')\n"
            "    obs, r, d, info = g.step(a)\n"
            "    rows.append([a, round(r, 12), round(obs['equity'], 6)])\n"
            "print(json.dumps(rows, sort_keys=True))\n"
        )
        run_a = subprocess.check_output([sys.executable, "-c", code], text=True)
        run_b = subprocess.check_output([sys.executable, "-c", code], text=True)
        self.assertEqual(run_a, run_b)
        self.assertGreater(len(json.loads(run_a)), 5)


if __name__ == "__main__":
    unittest.main()

