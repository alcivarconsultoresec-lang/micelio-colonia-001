"""Pruebas de MICELIO v5: banco ampliado, capacidades y ciclo de colonia.

Deterministas y sin red. Verifican lo que la misión exige demostrar:

* el banco tiene 12 tareas y dev/holdout son conjuntos distintos;
* una capacidad es ejecutable, versionada y deja procedencia;
* la utilidad se mide y una capacidad inútil no se propaga;
* la colonia ejecuta generaciones, gasta presupuesto y guarda estado reanudable.
"""

import json
import os
import random
import unittest
from unittest.mock import patch

from micelio import banco, capacidades, v5

try:
    from .helpers import RUNTIME_DIR, fresh_dir
except ImportError:  # discover -s tests
    from helpers import RUNTIME_DIR, fresh_dir


class TestBanco(unittest.TestCase):
    def test_doce_tareas(self):
        self.assertEqual(len(banco.ids()), 12)

    def test_determinista(self):
        genoma = {"estrategia": {"temperatura": 0.5, "exploracion": 0.4, "tasa_mutacion": 0.2}}
        primera = banco.evaluar(genoma, salt=0)
        segunda = banco.evaluar(genoma, salt=0)
        self.assertEqual(primera["score"], segunda["score"])

    def test_holdout_es_distinto_de_dev(self):
        genoma = {"estrategia": {"temperatura": 0.5, "exploracion": 0.4, "tasa_mutacion": 0.2}}
        comparacion = banco.evaluar_dev_holdout(genoma)
        self.assertNotEqual(comparacion["dev"], comparacion["holdout"])
        self.assertIn("generalizacion", comparacion)

    def test_genomas_distintos_puntuan_distinto(self):
        optimo = {"estrategia": {"temperatura": 0.2, "exploracion": 0.2, "tasa_mutacion": 0.35}}
        malo = {"estrategia": {"temperatura": 1.1, "exploracion": 0.9, "tasa_mutacion": 0.02}}
        self.assertGreater(banco.evaluar(optimo, salt=0)["score"],
                           banco.evaluar(malo, salt=0)["score"])


class TestCapacidades(unittest.TestCase):
    def setUp(self):
        self.catalogo = capacidades.catalogo_local()
        self.cap = self.catalogo["clasificacion"]

    def test_capacidad_ejecutable_con_procedencia(self):
        genoma = {"estrategia": {"temperatura": 0.5, "exploracion": 0.4, "tasa_mutacion": 0.2}}
        resultado = self.cap.ejecutar(genoma)
        self.assertEqual(resultado["capacidad"], "cap:clasificacion")
        self.assertIn("version", resultado)
        self.assertIn("procedencia", resultado)
        self.assertGreaterEqual(resultado["score"], 0.0)

    def test_ficha_versionada_y_hasheada(self):
        ficha = self.cap.ficha()
        self.assertEqual(ficha["version"], "1.0")
        self.assertEqual(len(ficha["hash"]), 12)

    def test_utilidad_negativa_no_propaga(self):
        genoma_bueno = {"estrategia": {"temperatura": 0.55, "exploracion": 0.6, "tasa_mutacion": 0.1}}
        poseedores = [{"genoma": genoma_bueno, "capacidades_ids": ["clasificacion"]}]
        # el control es mejor que el poseedor en esa tarea => utilidad negativa
        genoma_control = {"estrategia": {"temperatura": 0.55, "exploracion": 0.2, "tasa_mutacion": 0.1}}
        no_poseedores = [{"genoma": genoma_control, "capacidades_ids": []}]
        decision = capacidades.decidir_propagacion(self.cap, poseedores, no_poseedores)
        self.assertIn("utilidad", decision)
        self.assertFalse(decision["propagar"])

    def test_catalogo_cubre_todas_las_tareas(self):
        self.assertEqual(sorted(self.catalogo), banco.ids())


class TestCognicionExterna(unittest.TestCase):
    def test_cognicion_usa_cadena_comun_y_registra_failover(self):
        bateria = {"aritmetica": [], "extraccion": [], "clasificacion": []}
        respuesta = {
            "texto": "{\\"aritmetica\\": [], \\"extraccion\\": [], \\"clasificacion\\": []}",
            "modelo": "recursive/flint-v1.1:free",
            "proveedor": "openrouter",
            "latencia_ms": 120,
            "attempts": [{"model": "recursive/flint-v1.1:free"}],
            "provider_attempts": [
                {"proveedor": "deepseek", "ok": False, "error": "HTTP 402"},
                {"proveedor": "openrouter", "ok": True},
            ],
        }
        estado = {"consultas_usadas": 0}
        with patch("micelio.real_tasks.build_battery", return_value=(bateria, "PROMPT MICELIO")), \\
             patch("micelio.real_tasks.grade",
                   side_effect=[{"score": 0.1}, {"score": 0.95}]), \\
             patch("micelio.externo._consultar", return_value=respuesta) as consultar:
            resultado = v5.consultar_externo(estado)

        self.assertTrue(resultado["ok"])
        consultar.assert_called_once_with(
            "PROMPT MICELIO", max_tokens=700, temperature=0.2, attempts_limit=4)
        registro = estado["consultas"][0]
        self.assertEqual(registro["proveedor"], "openrouter")
        self.assertEqual([x["proveedor"] for x in registro["provider_attempts"]],
                         ["deepseek", "openrouter"])
        self.assertFalse(registro["provider_attempts"][0]["ok"])
        self.assertTrue(registro["provider_attempts"][1]["ok"])


class TestColonia(unittest.TestCase):
    def _config(self, base):
        return {
            "generaciones": 3, "poblacion": 6, "minutos": 1.0, "seed": 2026,
            "reanudar": False, "consultar": False, "consultas_max": 0,
            "tareas": banco.ids(), "mutacion": 0.2,
        }

    def test_ejecuta_y_guarda_estado(self):
        base = fresh_dir("v5-")
        resumen = v5.ejecutar(self._config(base), base=base)
        self.assertEqual(resumen["generaciones"], 3)
        self.assertTrue(os.path.exists(os.path.join(base, "estado.json")))
        self.assertGreater(len(resumen["historia"]), 0)
        self.assertIn("best_holdout", resumen["historia"][-1])

    def test_reanuda_sin_repetir_generaciones(self):
        base = fresh_dir("v5-re-")
        primera = v5.ejecutar(self._config(base), base=base)
        config = self._config(base)
        config["reanudar"] = True
        config["generaciones"] = 5
        segunda = v5.ejecutar(config, base=base)
        self.assertEqual(segunda["generaciones"], 5)
        self.assertGreaterEqual(segunda["generaciones"], primera["generaciones"])

    def test_presupuesto_se_consume(self):
        base = fresh_dir("v5-eco-")
        resumen = v5.ejecutar(self._config(base), base=base)
        with open(os.path.join(base, "estado.json"), encoding="utf-8") as handle:
            estado = json.load(handle)
        consumido = (estado["historia"][-1].get("economia", {}).get("totals") or {}).get("consumed", 0)
        self.assertGreater(float(consumido), 0.0)

    def test_sin_red_no_consulta(self):
        base = fresh_dir("v5-nored-")
        config = self._config(base)
        config["consultar"] = True  # pedido, pero no hay clave ni red autorizada
        resumen = v5.ejecutar(config, base=base)
        self.assertEqual(resumen["consultas_usadas"], 0)


if __name__ == "__main__":
    unittest.main()
