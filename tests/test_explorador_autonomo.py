"""Orden 4: mapa, curiosidad, objetivos, hipotesis y persistencia."""

import json
import os
import shutil
import unittest

from micelio.habitat_externo.explorador_autonomo import ExploradorAutonomo, MapaHabitat


def _hay_gym():
    import sys
    sys.path.insert(0, ".deps")
    try:
        import gymnasium
    except Exception:
        return False
    return hasattr(gymnasium, "make")


class ExploracionTests(unittest.TestCase):
    def setUp(self):
        self.raiz = os.path.join(".test-tmp", "autonomo")
        shutil.rmtree(self.raiz, ignore_errors=True)
        os.makedirs(self.raiz, exist_ok=True)

    def test_mapa_registra_y_persiste(self):
        m = MapaHabitat()
        m.registrar((1, 2, 3, 4), 0, 1.0, (2, 2, 3, 4), False)
        m.registrar((1, 2, 3, 4), 1, 1.0, (0, 2, 3, 4), False)
        cob = m.cobertura(480)
        self.assertGreaterEqual(cob["conocidos"], 2)
        ruta = os.path.join(self.raiz, "mapa.json")
        m.guardar(ruta)
        c = MapaHabitat.cargar(ruta)
        self.assertEqual(len(c.estados), len(m.estados))

    @unittest.skipUnless(_hay_gym(), "gymnasium no instalado")
    def test_explorador_formula_objetivos_y_dashboard(self):
        e = ExploradorAutonomo(self.raiz, semilla=3)
        identidad = e.identidad
        e.correr(episodios=3, eval_semillas=2)
        self.assertGreater(len(e.objetivos), 0)
        self.assertGreater(len(e.hipotesis), 0)
        self.assertGreater(len(e.mapa.estados), 0)
        e2 = ExploradorAutonomo(self.raiz, semilla=3)
        self.assertEqual(e2.identidad, identidad)
        texto = open(os.path.join(self.raiz, "tablero.html"), encoding="utf-8").read()
        self.assertIn("Mapa del hábitat", texto)
        self.assertIn('http-equiv="refresh"', texto)
        datos = json.load(open(os.path.join(self.raiz, "resultado.json"), encoding="utf-8"))
        self.assertIn("cobertura", datos)
        self.assertTrue(datos["curiosidad"])
