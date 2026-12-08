"""Pruebas de colonización de espacios nuevos (MICELIO v6)."""

import json
import os
import unittest

from micelio import banco, colonizacion

try:
    from .helpers import fresh_dir
except ImportError:  # discover -s tests
    from helpers import fresh_dir


class TestEspacios(unittest.TestCase):
    def test_los_habitats_cubren_todo_el_banco(self):
        cubiertos = set()
        for tareas in colonizacion.HABITATS.values():
            cubiertos.update(tareas)
        self.assertEqual(cubiertos, set(banco.ids()))

    def test_adyacencia_simetrica_y_valida(self):
        for origen, vecinos in colonizacion.ADYACENCIA.items():
            self.assertIn(origen, colonizacion.HABITATS)
            for vecino in vecinos:
                self.assertIn(vecino, colonizacion.HABITATS)
                self.assertIn(origen, colonizacion.ADYACENCIA[vecino])


class TestColonias(unittest.TestCase):
    def _config(self, generaciones=12):
        return {"generaciones": generaciones, "tamano_colonia": 8, "max_colonias": 6,
                "habitat_inicial": "cuenca", "seed": 2026, "reanudar": False}

    def test_fundacion_y_paso(self):
        import random
        rng = random.Random(1)
        colonia = colonizacion.colonia_fundadora(rng, "cuenca", 6)
        self.assertEqual(len(colonia["esporas"]), 6)
        estado = {"generacion": 0, "colonias": [colonia], "historia": [],
                  "espacios": {n: {"tareas": list(t)} for n, t in colonizacion.HABITATS.items()},
                  "adyacencia": {n: list(v) for n, v in colonizacion.ADYACENCIA.items()}}
        resultado = colonizacion.paso(estado, rng, self._config())
        self.assertEqual(resultado["generacion"], 1)
        self.assertIn("habitats", resultado)
        self.assertTrue(estado["historia"])

    def test_coloniza_espacios_nuevos(self):
        base = fresh_dir("colon-")
        resumen = colonizacion.ejecutar(self._config(16), base=base)
        self.assertGreaterEqual(len(resumen["habitats_ocupados"]), 2)
        self.assertGreaterEqual(resumen["colonias_vivas"], 2)
        self.assertGreaterEqual(resumen["colonias_fundadas"], 1)

    def test_persistencia_y_reanudacion(self):
        base = fresh_dir("colon-re-")
        primera = colonizacion.ejecutar(self._config(4), base=base)
        self.assertEqual(primera["generaciones"], 4)
        ruta = os.path.join(base, "estado.json")
        with open(ruta, encoding="utf-8") as handle:
            estado = json.load(handle)
        self.assertEqual(estado["generacion"], 4)

        config = self._config(9)
        config["reanudar"] = True
        segunda = colonizacion.ejecutar(config, base=base)
        self.assertEqual(segunda["generaciones"], 9)

    def test_la_serie_muestra_crecimiento(self):
        base = fresh_dir("colon-serie-")
        resumen = colonizacion.ejecutar(self._config(16), base=base)
        habitats = [punto["habitats"] for punto in resumen["serie"]]
        self.assertGreaterEqual(max(habitats), 3)
        self.assertLessEqual(habitats[0], 2)  # arranca con una colonia (y puede fundar en la 1)
        self.assertGreaterEqual(habitats[-1], max(habitats) - 1)  # no colapsa


if __name__ == "__main__":
    unittest.main()
