import unittest

from micelio.game001 import Bar, Game001, synthetic_bars


class Game001Tests(unittest.TestCase):
    def test_synthetic_world_is_reproducible(self):
        self.assertEqual(synthetic_bars(41, 20), synthetic_bars(41, 20))
        self.assertNotEqual(synthetic_bars(41, 20), synthetic_bars(42, 20))

    def test_observation_does_not_expose_future_bars(self):
        game = Game001(seed=3, episode_length=8, window=4)
        observation = game.reset(seed=3)
        self.assertEqual(len(observation["bars"]), 4)
        self.assertNotIn("future", observation)
        self.assertEqual(observation["actions"], [
            "CLOSE", "HOLD", "OPEN_LONG", "OPEN_SHORT", "WAIT"
        ])

    def test_trade_net_includes_entry_and_exit_fees(self):
        bars = [
            Bar(100, 100, 100, 100, 1),
            Bar(100, 102, 100, 102, 1),
            Bar(103, 104, 103, 103, 1),
        ]
        game = Game001(
            bars, episode_length=2, window=1, fee=0.02,
            positive_close_bonus=0.1
        )
        game.step("OPEN_LONG")
        _, _, done, info = game.step("CLOSE")
        trade = info["closed_trade"]
        self.assertTrue(done)
        self.assertAlmostEqual(trade["gross"], 3.0)
        self.assertAlmostEqual(trade["net"], 2.96)
        self.assertAlmostEqual(info["realized_net"], 2.96)
        self.assertAlmostEqual(info["equity"], 10002.96)

    def test_terminal_episode_liquidates_open_position(self):
        game = Game001(seed=8, episode_length=2, window=1)
        game.step("OPEN_LONG")
        _, _, done, info = game.step("HOLD")
        self.assertTrue(done)
        self.assertIsNone(game.position)
        self.assertIn("terminal_liquidation", info)

    def test_rejects_invalid_position_actions(self):
        game = Game001(seed=2, episode_length=4, window=1)
        with self.assertRaises(ValueError):
            game.step("CLOSE")
        game.step("OPEN_LONG")
        with self.assertRaises(ValueError):
            game.step("OPEN_SHORT")


if __name__ == "__main__":
    unittest.main()
