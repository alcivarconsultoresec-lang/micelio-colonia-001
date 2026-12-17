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

    def test_cooperacion_ecologica_conecta_colonias_y_habitat_persistente(self):
        import random
        base = fresh_dir("colon-cooperacion-")
        rng = random.Random(77)
        cuenca = colonizacion.colonia_fundadora(rng, "cuenca", 2)
        cruce = colonizacion.colonia_fundadora(rng, "cruce", 2)
        capacidad = "clasificacion"
        for espora in cuenca["esporas"]:
            espora["capacidades"] = ["ordenamiento"]
        for espora in cruce["esporas"]:
            espora["capacidades"] = [capacidad]
        estado = {
            "generacion": 0,
            "colonias": [cuenca, cruce],
            "historia": [],
            "espacios": {n: {"tareas": list(t)} for n, t in colonizacion.HABITATS.items()},
            "adyacencia": {n: list(v) for n, v in colonizacion.ADYACENCIA.items()},
            "mundo": colonizacion.mundo.inicial(),
        }
        config = self._config(2)
        config["tamano_colonia"] = 2
        config.update({"capacidades": True, "cooperacion_ecologica": True,
                       "umbral_cooperacion": 0.0, "max_colonias": 6,
                       "_base_run": base})
        resultado = colonizacion.paso(estado, rng, config)
        ruta = os.path.join(base, "habitat", "tablero.json")
        self.assertTrue(os.path.exists(ruta))
        with open(ruta, encoding="utf-8") as handle:
            tablero = json.load(handle)
        tipos = {p["tipo"] for p in tablero["publicaciones"]}
        self.assertIn("necesidad_ecologica", tipos)
        self.assertIn("oferta_ecologica", tipos)
        self.assertTrue(any(t.startswith("transferencia_ecologica_") for t in tipos))
        self.assertTrue(estado.get("mapa_colonias_habitat"))
        self.assertTrue(os.path.exists(os.path.join(base, "habitat", "eventos.jsonl")))
        self.assertGreaterEqual(resultado["generacion"], 1)

    def test_mapa_de_colonias_se_conserva_en_checkpoint_compacto(self):
        estado = {"generacion": 1, "colonias": [], "historia": [],
                  "mapa_colonias_habitat": {"c_1": "col-1"}}
        compacto = colonizacion._compactar(estado)
        self.assertEqual(compacto["mapa_colonias_habitat"], {"c_1": "col-1"})

    def test_la_serie_muestra_crecimiento(self):
        base = fresh_dir("colon-serie-")
        resumen = colonizacion.ejecutar(self._config(16), base=base)
        habitats = [punto["habitats"] for punto in resumen["serie"]]
        self.assertGreaterEqual(max(habitats), 3)
        self.assertLessEqual(habitats[0], 2)  # arranca con una colonia (y puede fundar en la 1)
        self.assertGreaterEqual(habitats[-1], max(habitats) - 1)  # no colapsa

class TestLimiteEcologico(unittest.TestCase):
    def test_cooperacion_ecologica_puede_limitarse_a_un_ciclo_diario(self):
        import random
        base = fresh_dir("colon-coop-cada-")
        rng = random.Random(2026)
        colonia = colonizacion.colonia_fundadora(rng, "cuenca", 2)
        for espora in colonia["esporas"]:
            espora["capacidades"] = ["clasificacion"]
        estado = {
            "generacion": 0, "colonias": [colonia], "historia": [],
            "espacios": {n: {"tareas": list(t)} for n, t in colonizacion.HABITATS.items()},
            "adyacencia": {n: list(v) for n, v in colonizacion.ADYACENCIA.items()},
            "mundo": colonizacion.mundo.inicial(),
        }
        config = {"generaciones": 24, "tamano_colonia": 2, "max_colonias": 6,
                  "habitat_inicial": "cuenca", "seed": 2026, "reanudar": False,
                  "capacidades": True, "cooperacion_ecologica": True,
                  "cooperacion_cada": 24, "_base_run": base}
        colonizacion.paso(estado, rng, config)
        self.assertFalse(os.path.exists(os.path.join(base, "habitat")))
        estado["generacion"] = 23
        colonizacion.paso(estado, rng, config)
        self.assertTrue(os.path.isfile(os.path.join(base, "habitat", "eventos.jsonl")))

    def test_catalogo_de_herramientas_se_conserva_en_checkpoint(self):
        estado = {
            "generacion": 1, "colonias": [], "historia": [],
            "herramientas": {"clasificacion": {
                "exportaciones": 3, "ganancia_media": 0.25,
                "espacios": ["cuenca", "ladera"]}},
        }
        compacto = colonizacion._compactar(estado)
        self.assertEqual(compacto["herramientas"]["clasificacion"]["exportaciones"], 3)
        self.assertEqual(compacto["herramientas"]["clasificacion"]["espacios"],
                         ["cuenca", "ladera"])

    def test_cero_significa_expansion_sin_techo_ecologico(self):
        config = {"max_colonias": 0, "max_colonias_seguridad": 2000}
        self.assertTrue(colonizacion._puede_crear_colonia(1, config))
        self.assertTrue(colonizacion._puede_crear_colonia(1999, config))
        self.assertFalse(colonizacion._puede_crear_colonia(2000, config))

    def test_limite_positivo_se_conserva(self):
        config = {"max_colonias": 8, "max_colonias_seguridad": 2000}
        self.assertTrue(colonizacion._puede_crear_colonia(7, config))
        self.assertFalse(colonizacion._puede_crear_colonia(8, config))



if __name__ == "__main__":
    unittest.main()
