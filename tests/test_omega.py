"""Pruebas de la Directiva Ω: propósito persistente, deriva y observatorio."""

import json
import os
import unittest

from micelio import observatorio, proposito

try:
    from .helpers import RUNTIME_DIR, fresh_dir
except ImportError:  # discover -s tests
    from helpers import RUNTIME_DIR, fresh_dir


class TestProposito(unittest.TestCase):
    def test_digest_del_documento_canonico(self):
        info = proposito.digest(RUNTIME_DIR)
        self.assertTrue(info["ok"], "falta DIRECTIVA_OMEGA.md")
        self.assertEqual(len(info["digest"]), 64)
        self.assertGreater(info["bytes"], 1000)

    def test_inyectar_incluye_mision_y_clausulas(self):
        compacto = proposito.inyectar(RUNTIME_DIR)
        self.assertIn("MICELIO", compacto["mision"])
        self.assertGreaterEqual(len(compacto["clausulas"]), 6)
        self.assertTrue(compacto["directiva_presente"])

    def test_verificar_detecta_cambio_de_proposito(self):
        estado = {"proposito": proposito.inyectar(RUNTIME_DIR)}
        self.assertTrue(proposito.verificar(estado, RUNTIME_DIR)["ok"])
        estado["proposito"]["digest_directiva"] = "0" * 64
        resultado = proposito.verificar(estado, RUNTIME_DIR)
        self.assertFalse(resultado["ok"])
        self.assertIn("reinyectar", resultado["motivo"])

    def test_verificar_sin_proposito(self):
        self.assertFalse(proposito.verificar({}, RUNTIME_DIR)["ok"])

    def test_deriva_por_estancamiento(self):
        historial = [{"best_holdout": 0.6} for _ in range(4)]
        deriva = proposito.detectar_deriva(historial)
        self.assertTrue(any(a["tipo"] == "estancamiento" for a in deriva["alertas"]))
        self.assertTrue(deriva["deriva"])

    def test_deriva_por_brecha_entrenamiento_evaluacion(self):
        historial = [{"best_dev": 0.97, "best_holdout": 0.55}]
        deriva = proposito.detectar_deriva(historial)
        self.assertTrue(any(a["tipo"] == "deriva_entrenamiento_evaluacion" for a in deriva["alertas"]))

    def test_deriva_por_experimento_sin_evidencia(self):
        deriva = proposito.detectar_deriva([{"best_holdout": 0.5}],
                                           [{"id": "x", "configuracion": {}, "evidencia": []}])
        self.assertTrue(any(a["tipo"] == "experimento_sin_evidencia" for a in deriva["alertas"]))

    def test_sin_deriva_con_progreso(self):
        historial = [{"best_dev": 0.5, "best_holdout": 0.48, "capacidades": ["a"]},
                     {"best_dev": 0.6, "best_holdout": 0.58, "capacidades": ["a", "b"]}]
        deriva = proposito.detectar_deriva(historial)
        self.assertFalse(deriva["deriva"])

    def test_plan_usa_categorias_autorizadas(self):
        deriva = proposito.detectar_deriva([{"best_holdout": 0.6}] * 4)
        plan = proposito.seleccionar_siguiente(deriva["alertas"])
        self.assertTrue(plan)
        for paso in plan:
            self.assertIn(paso["categoria"], proposito.CATEGORIAS)


class TestObservatorio(unittest.TestCase):
    def _runs_sintetico(self, base):
        colonia = os.path.join(base, "v5")
        os.makedirs(colonia, exist_ok=True)
        estado = {
            "version": "5.0",
            "generacion": 3,
            "poblacion": [{"id": "e_1"}],
            "consultas_usadas": 0,
            "historia": [{"generacion": 3, "best_dev": 0.8, "best_holdout": 0.6,
                          "diversidad_capacidades": 2, "capacidades": ["clasificacion"],
                          "transferencias": [], "economia": {}}],
        }
        with open(os.path.join(colonia, "estado.json"), "w", encoding="utf-8") as handle:
            json.dump(estado, handle)
        return estado

    def test_recolectar_y_generar_html(self):
        base = fresh_dir("obs-")
        self._runs_sintetico(base)
        experimentos = os.path.join(base, "experimentos")
        os.makedirs(experimentos, exist_ok=True)
        datos = observatorio.recolectar(repo=RUNTIME_DIR, runs=base, experimentos=experimentos)
        self.assertEqual(datos["colonia"]["generacion"], 3)
        html = observatorio.generar_html(datos)
        self.assertIn("<!DOCTYPE html>", html)
        for seccion in ("Identidad y estado", "Evolución", "Inteligencia y aprendizaje",
                        "Autonomía", "Integridad y evidencia"):
            self.assertIn(seccion, html)
        self.assertNotIn("None", html)
        self.assertIn("0.8", html)

    def test_exportar_escribe_html_y_json(self):
        base = fresh_dir("obs-exp-")
        self._runs_sintetico(base)
        destino = os.path.join(base, "reportes", "observatorio.html")
        resumen = observatorio.exportar(repo=RUNTIME_DIR, runs=base,
                                        experimentos=os.path.join(base, "experimentos"),
                                        destino_html=destino,
                                        destino_json=os.path.join(base, "reportes", "observatorio.json"))
        self.assertTrue(os.path.exists(destino))
        self.assertGreater(resumen["bytes_html"], 2000)
        with open(resumen["json"], encoding="utf-8") as handle:
            datos = json.load(handle)
        self.assertIn("deriva", datos)


if __name__ == "__main__":
    unittest.main()
