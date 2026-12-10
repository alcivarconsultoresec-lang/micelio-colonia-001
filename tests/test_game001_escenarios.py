"""GAME-001C: scenario families, profile matrix and frozen baselines."""

import random
import unittest

from micelio.game001.escenarios import FAMILIAS, generar
from micelio.game001.matriz import PERFILES, _politica_aleatoria, _politica_impulso, _politica_wait


class EscenariosTests(unittest.TestCase):
    def test_ten_families_are_deterministic(self):
        self.assertEqual(len(FAMILIAS), 10)
        for nombre in FAMILIAS:
            self.assertEqual(generar(nombre, seed=4)["bars"], generar(nombre, seed=4)["bars"])

    def test_families_are_not_identical(self):
        firmas = set()
        for nombre in FAMILIAS:
            barras = generar(nombre, seed=1)["bars"]
            firmas.add(tuple(round(b.close, 4) for b in barras[:5]))
        self.assertGreater(len(firmas), 7)

    def test_costs_vary_between_families(self):
        fees = {generar(n, seed=1)["fee"] for n in FAMILIAS}
        self.assertGreaterEqual(len(fees), 3)

    def test_invalid_family_is_rejected(self):
        with self.assertRaises(ValueError):
            generar("no_existe")

    def test_profiles_are_increasing_and_labelled(self):
        self.assertLess(PERFILES["smoke"]["episodios"], PERFILES["standard"]["episodios"])
        self.assertLess(PERFILES["standard"]["episodios"], PERFILES["full"]["episodios"])
        self.assertEqual(PERFILES["full"]["entrenamientos"], 10)
        self.assertEqual(PERFILES["full"]["eval_semillas"], 300)

    def test_baselines_only_choose_legal_actions(self):
        from micelio.game001 import Game001
        from micelio.game001.providers import BarProvider
        esc = generar("lateral", seed=2)
        game = Game001(provider=BarProvider(esc["bars"]), episode_length=20,
                       window=4, fee=esc["fee"])
        obs = game.reset(seed=2)
        rng = random.Random(3)
        for politica in (_politica_wait, _politica_impulso, _politica_aleatoria(rng)):
            while not game.done:
                accion = politica(obs)
                self.assertIn(accion, obs["actions"])
                obs, _, _, _ = game.step(accion)
