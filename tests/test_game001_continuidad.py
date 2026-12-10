"""Local checkpoints: save and resume without DeepSeek, network or keys."""

import os
import shutil
import unittest

from micelio.game001 import Game001
from micelio.game001.continuidad import cargar, guardar


def _politica(game):
    acts = game.legal_actions()
    return "OPEN_LONG" if "OPEN_LONG" in acts else ("CLOSE" if "CLOSE" in acts else "WAIT")


class ContinuidadTests(unittest.TestCase):
    def setUp(self):
        self.raiz = os.path.join(".test-tmp", "continuidad")
        shutil.rmtree(self.raiz, ignore_errors=True)
        os.makedirs(self.raiz, exist_ok=True)
        self.ruta = os.path.join(self.raiz, "checkpoint.json")

    def test_resume_matches_uninterrupted_run(self):
        continuo = Game001(seed=21, episode_length=20, window=3, fee=0.02)
        while not continuo.done:
            continuo.step(_politica(continuo))

        parcial = Game001(seed=21, episode_length=20, window=3, fee=0.02)
        for _ in range(6):
            parcial.step(_politica(parcial))
        guardar(parcial, self.ruta)
        reanudado = cargar(self.ruta)
        while not reanudado.done:
            reanudado.step(_politica(reanudado))

        self.assertAlmostEqual(reanudado.equity(), continuo.equity(), places=9)
        self.assertEqual(len(reanudado.closed_trades), len(continuo.closed_trades))
        self.assertAlmostEqual(reanudado.total_reward, continuo.total_reward, places=9)

    def test_checkpoint_at_done_stays_done(self):
        game = Game001(seed=3, episode_length=4, window=1)
        while not game.done:
            game.step(_politica(game))
        guardar(game, self.ruta)
        reanudado = cargar(self.ruta)
        self.assertTrue(reanudado.done)
        with self.assertRaises(RuntimeError):
            reanudado.step("WAIT")

    def test_no_repeated_rewards_on_resume(self):
        original = Game001(seed=9, episode_length=12, window=2)
        for _ in range(5):
            original.step(_politica(original))
        antes = original.total_reward
        guardar(original, self.ruta)
        reanudado = cargar(self.ruta)
        self.assertAlmostEqual(reanudado.total_reward, antes, places=9)
        self.assertEqual(reanudado.index, original.index)
        while not reanudado.done:
            reanudado.step(_politica(reanudado))
        while not original.done:
            original.step(_politica(original))
        self.assertAlmostEqual(reanudado.total_reward, original.total_reward, places=9)
