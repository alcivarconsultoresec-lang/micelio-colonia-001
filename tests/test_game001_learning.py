"""GAME-001B: local learner, masks, persistence and offline execution."""

import json
import os
import shutil
import unittest

from micelio.game001 import Game001
from micelio.game001.features import estado, vector
from micelio.game001.qlearning import AgenteQ
from micelio.game001.train import baseline_aleatorio, evaluar, main


class LearningTests(unittest.TestCase):
    def setUp(self):
        self.raiz = os.path.join(".test-tmp", "learning")
        shutil.rmtree(self.raiz, ignore_errors=True)
        os.makedirs(self.raiz, exist_ok=True)

    def _obs(self, seed=5):
        game = Game001(seed=seed, episode_length=6, window=4)
        obs = game.reset(seed=seed)
        return game, obs

    def test_features_are_deterministic_and_causal(self):
        _, obs = self._obs()
        self.assertEqual(vector(obs), vector(obs))
        self.assertEqual(len(vector(obs)["retornos"]), 8)
        self.assertIsInstance(estado(obs), str)

    def test_agent_only_chooses_legal_actions(self):
        game, obs = self._obs()
        agente = AgenteQ(epsilon=1.0, semilla=3)
        for _ in range(30):
            accion = agente.elegir(obs, tuple(obs["actions"]))
            self.assertIn(accion, obs["actions"])
            obs, _, done, _ = game.step(accion)
            if done:
                break

    def test_q_update_changes_value(self):
        agente = AgenteQ(alfa=0.5, gamma=0.0, epsilon=0.0, semilla=1)
        _, obs = self._obs()
        antes = agente.q.get(estado(obs), {}).get("WAIT", 0.0)
        agente.aprender(obs, "WAIT", 1.0, None, tuple(obs["actions"]), True)
        despues = agente.q[estado(obs)]["WAIT"]
        self.assertNotEqual(antes, despues)
        self.assertAlmostEqual(despues, 0.5)

    def test_model_save_load_and_resume(self):
        ruta = os.path.join(self.raiz, "modelo.json")
        agente = AgenteQ(semilla=2)
        _, obs = self._obs()
        agente.aprender(obs, obs["actions"][0], 0.5, None, tuple(obs["actions"]), True)
        agente.guardar(ruta)
        cargado = AgenteQ.cargar(ruta)
        self.assertEqual(cargado.q, agente.q)

    def test_no_network_imports_in_learner(self):
        base = os.path.dirname(os.path.dirname(__file__))
        for nombre in ("features.py", "qlearning.py", "train.py"):
            texto = open(os.path.join(base, "micelio", "game001", nombre), encoding="utf-8").read()
            for prohibido in ("urllib", "requests", "http://", "https://"):
                self.assertNotIn(prohibido, texto, "%s importa/red: %s" % (nombre, prohibido))

    def test_tiny_training_run_is_offline_and_comparable(self):
        salida = os.path.join(self.raiz, "run")
        main(["--episodios", "15", "--eval-semillas", "4", "--salida", salida])
        datos = json.load(open(os.path.join(salida, "resultado.json"), encoding="utf-8"))
        comparacion = datos["comparacion"]
        for clave in ("media_agente", "media_baseline", "diferencia_media",
                      "operaciones_agente", "operaciones_baseline", "sin_red", "sin_clave"):
            self.assertIn(clave, comparacion)
        self.assertTrue(comparacion["sin_red"])
        self.assertTrue(os.path.exists(os.path.join(salida, "modelo.json")))
        self.assertTrue(len(datos["evaluado"]) == 4 and len(datos["baseline"]) == 4)
