"""Habitat externo Gymnasium: adaptador, explorador, persistencia y dashboard."""

import json
import os
import shutil
import unittest

from micelio.habitat_externo.gym_adapter import discretizar


def _hay_gym():
    import importlib.util, sys
    sys.path.insert(0, ".deps")
    return importlib.util.find_spec("gymnasium") is not None


class HabitatExternoTests(unittest.TestCase):
    def setUp(self):
        self.raiz = os.path.join(".test-tmp", "externo")
        shutil.rmtree(self.raiz, ignore_errors=True)
        os.makedirs(self.raiz, exist_ok=True)

    @unittest.skipUnless(_hay_gym(), "gymnasium no instalado en .deps")
    def test_adaptador_observa_y_actua(self):
        from micelio.habitat_externo.gym_adapter import GymHabitat
        h = GymHabitat(deps=".deps")
        obs = h.reiniciar(semilla=3)
        self.assertEqual(len(obs), 4)
        obs2, r, terminado = h.actuar(1)
        self.assertEqual(len(obs2), 4)
        self.assertIn(r, (1.0,))
        self.assertIn(terminado, (True, False))
        h.cerrar()

    def test_discretizacion_estable(self):
        self.assertEqual(discretizar((0.0, 0.0, 0.0, 0.0)),
                         (3, 2, 2, 2))
        self.assertNotEqual(discretizar((2.4, 2.0, 0.3, 2.0)), (3, 2, 2, 2))

    @unittest.skipUnless(_hay_gym(), "gymnasium no instalado en .deps")
    def test_explorador_persiste_identidad_y_q(self):
        from micelio.habitat_externo.explorador import Explorador
        e = Explorador(self.raiz, semilla=3)
        identidad = e.identidad
        e.correr(episodios=3, semillas_eval=2)
        self.assertEqual(len(e.q), len(e.q))
        e2 = Explorador(self.raiz, semilla=3)
        self.assertEqual(e2.identidad, identidad)
        self.assertEqual(e2.q, e.q)
        texto = open(os.path.join(self.raiz, "tablero.html"), encoding="utf-8").read()
        self.assertIn('http-equiv="refresh"', texto)
        self.assertIn("HABITAT EXTERNO", texto)
        datos = json.load(open(os.path.join(self.raiz, "resultado.json"), encoding="utf-8"))
        self.assertIn("mejora", datos)
