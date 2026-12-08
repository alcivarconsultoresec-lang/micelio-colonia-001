"""Pruebas del ciclo autorrecursivo, de los órganos y de la autoobservación.

Todo es determinista y local: no toca red ni consume cuota. Se verifica que:

* el diagnóstico de arquitectura encuentra módulos reales;
* un órgano no ejecuta nada sin masa crítica y sí computa con ella;
* el ciclo evolutivo es reproducible con la misma semilla;
* el holdout es un conjunto distinto del de desarrollo;
* la economía limita de verdad la reproducción (se consume presupuesto);
* las mutaciones respetan sus límites.
"""

import os
import random
import unittest

from micelio import arquitectura, autorecursivo, organos

try:
    from .helpers import RUNTIME_DIR, fresh_dir
except ImportError:  # discover -s tests
    from helpers import RUNTIME_DIR, fresh_dir


class TestArquitectura(unittest.TestCase):
    def test_inventario_detecta_modulos_reales(self):
        inventario = arquitectura.inventario(RUNTIME_DIR)
        nombres = {item["modulo"] for item in inventario}
        self.assertIn("evaluator", nombres)
        self.assertIn("autorecursivo", nombres)
        self.assertGreater(sum(item.get("lineas", 0) for item in inventario), 1000)

    def test_diagnostico_produce_hallazgos(self):
        diagnostico = arquitectura.diagnosticar(RUNTIME_DIR)
        self.assertGreaterEqual(diagnostico["modulos"], 10)
        self.assertTrue(diagnostico["hallazgos"])
        self.assertIn("severidad", diagnostico["hallazgos"][0])

    def test_config_normalizada_rechaza_valores_invalidos(self):
        config = arquitectura.config_normalizada({"seleccion": "inventada", "elitismo": 99})
        self.assertEqual(config["seleccion"], arquitectura.CONFIG_BASE["seleccion"])
        self.assertEqual(config["elitismo"], arquitectura.CONFIG_BASE["elitismo"])

    def test_variantes_son_validas_y_distintas(self):
        rng = random.Random(3)
        base = arquitectura.config_normalizada(arquitectura.CONFIG_BASE)
        variantes = arquitectura.generar_variantes(base, rng, 5)
        self.assertGreaterEqual(len(variantes), 1)
        for variante in variantes:
            self.assertNotEqual(arquitectura.clave_config(variante), arquitectura.clave_config(base))
            for clave, valores in arquitectura.MECANISMOS.items():
                self.assertIn(variante[clave], valores)


def _espora(sid, rol, temperatura=0.6, exploracion=0.3, mutacion=0.1):
    return {
        "spore_id": sid,
        "role": rol,
        "status": "elite",
        "genome": {"estrategia": {"temperatura": temperatura,
                                  "exploracion": exploracion,
                                  "tasa_mutacion": mutacion}},
    }


class TestOrganos(unittest.TestCase):
    def test_sin_masa_critica_no_ejecuta(self):
        estado = organos.OrganoPlanificador().ejecutar([_espora("a", "analista")], {"tareas": []})
        self.assertEqual(estado["estado"], "missing_tissue")
        self.assertIsNone(estado["resultado"])

    def test_planificador_con_masa_critica_ordena_por_valor(self):
        esporas = [_espora("a", "arquitecta"), _espora("b", "analista"), _espora("c", "analista")]
        tareas = [{"nombre": "costosa", "coste": 5, "valor": 1},
                  {"nombre": "rentable", "coste": 1, "valor": 9}]
        estado = organos.OrganoPlanificador().ejecutar(esporas, {"tareas": tareas})
        self.assertEqual(estado["estado"], "operativo")
        self.assertEqual(estado["resultado"]["plan"][0]["nombre"], "rentable")

    def test_homeostasis_reacciona_a_los_recursos(self):
        esporas = [_espora("a", "estabilizadora"), _espora("b", "exploradora")]
        rico = organos.OrganoHomeostasis().ejecutar(esporas, {"recursos": 120.0, "presion": 0.0})["resultado"]
        pobre = organos.OrganoHomeostasis().ejecutar(esporas, {"recursos": 30.0, "presion": 0.4})["resultado"]
        self.assertGreater(rico["mutacion_sugerida"], pobre["mutacion_sugerida"])
        self.assertEqual(rico["accion"], "explorar")

    def test_memoria_consolida_lecciones(self):
        esporas = [_espora("a", "analista"), _espora("b", "colonizadora")]
        estado = organos.OrganoMemoria().ejecutar(
            esporas, {"experiencias": [{"generacion": 1, "score": 0.5},
                                       {"generacion": 2, "score": 0.8}]})
        self.assertEqual(estado["resultado"]["lecciones"][0]["score"], 0.8)
        self.assertGreater(estado["resultado"]["umbral_aceptacion"], 0.0)

    def test_cobertura_agregada(self):
        esporas = [_espora("a", "arquitecta"), _espora("b", "analista"), _espora("c", "analista"),
                   _espora("d", "estabilizadora"), _espora("e", "exploradora"),
                   _espora("f", "colonizadora")]
        informe = organos.evaluar_organos(esporas, {"tareas": [], "recursos": 100.0, "experiencias": []})
        self.assertEqual(informe["total"], 3)
        self.assertGreaterEqual(informe["operativos"], 2)


class TestCiclo(unittest.TestCase):
    def test_reproducible_con_misma_semilla(self):
        base = fresh_dir("auto-a-")
        primera = autorecursivo.ejecutar_ciclo(arquitectura.CONFIG_BASE, generaciones=4,
                                               poblacion=8, seed=5,
                                               workdir=os.path.join(base, "a"))
        segunda = autorecursivo.ejecutar_ciclo(arquitectura.CONFIG_BASE, generaciones=4,
                                               poblacion=8, seed=5,
                                               workdir=os.path.join(base, "b"))
        self.assertEqual(primera["dev_best"], segunda["dev_best"])
        self.assertEqual(primera["holdout_best"], segunda["holdout_best"])

    def test_holdout_es_otro_conjunto(self):
        base = fresh_dir("auto-h-")
        resultado = autorecursivo.ejecutar_ciclo(arquitectura.CONFIG_BASE, generaciones=4,
                                                 poblacion=8, seed=5, workdir=base)
        self.assertNotEqual(resultado["dev_best"], resultado["holdout_best"])
        self.assertGreaterEqual(resultado["holdout_best"], 0.0)
        self.assertLessEqual(resultado["holdout_best"], 1.0)

    def test_economia_consume_presupuesto(self):
        base = fresh_dir("auto-e-")
        resultado = autorecursivo.ejecutar_ciclo(arquitectura.CONFIG_BASE, generaciones=6,
                                                 poblacion=12, seed=5, workdir=base)
        self.assertGreater(resultado["cupo_total"], 0)
        consumido = (resultado["economia"].get("totals") or {}).get("consumed", 0.0)
        self.assertGreater(float(consumido), 0.0)

    def test_mutacion_respeta_limites(self):
        rng = random.Random(1)
        genoma = autorecursivo.nuevo_genoma(rng, 1)
        for _ in range(50):
            genoma = autorecursivo._mutar(autorecursivo.nuevo_genoma(rng, 2, padre=genoma), rng, 1.0)
        estrategia = genoma["estrategia"]
        self.assertGreaterEqual(estrategia["temperatura"], 0.05)
        self.assertLessEqual(estrategia["temperatura"], 1.2)
        self.assertGreaterEqual(estrategia["exploracion"], 0.02)
        self.assertLessEqual(estrategia["exploracion"], 0.95)
        self.assertGreaterEqual(estrategia["tasa_mutacion"], 0.01)
        self.assertLessEqual(estrategia["tasa_mutacion"], 0.5)


if __name__ == "__main__":
    unittest.main()
