"""Pruebas del ciclo de cooperación dirigido por necesidades entre colonias."""
import os
import shutil
import unittest

from micelio.habitat import Habitat, Planificador
from micelio.habitat.manifiesto import Herramienta

BASE = ".test-tmp/cooperacion"


def herramienta_suma():
    return Herramienta(
        "herr-suma-cooperativa", "suma cooperativa", "calculo",
        "def main(entrada):\n    return {'resultado': entrada.get('valor', 0) + 1}\n",
        {"entrada": "objeto con valor", "salida": "resultado incrementado"},
        {"origen": "colonia-calculo", "fecha": "2026-12-15"},
        pruebas=[{"nombre": "prueba interna", "entrada": {"valor": 1},
                  "salida": {"resultado": 2}}],
        etiquetas=["calculo", "suma", "incremento"])


class TestCooperacionEntreColonias(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(BASE, ignore_errors=True)
        os.makedirs(BASE, exist_ok=True)
        self.habitat = Habitat(os.path.join(BASE, "habitat"), "cooperacion-test")
        self.plan = Planificador(self.habitat)
        self.solicitante = self.habitat.crear_colonia("solicitante", ["operaciones"])
        self.oferente = self.habitat.crear_colonia("oferente", ["calculo", "suma"])
        self.herramienta = herramienta_suma()
        self.habitat.registrar_herramienta(self.herramienta, self.oferente["id"])

    def test_ciclo_completo_necesidad_descubrimiento_oferta_holdout_feedback(self):
        necesidad = self.plan.encolar(
            "detectar_necesidad_capacidad", self.solicitante["id"],
            {"capacidad": "suma", "especialidades": ["calculo"],
             "evidencia": {"tarea": "incrementar valor", "score": 0.2}})
        self.plan.procesar()
        self.assertEqual(necesidad["estado"], "completada")
        solicitud_id = necesidad["resultado"]["solicitud_id"]

        descubrimiento = self.plan.encolar(
            "descubrir_necesidades", self.oferente["id"],
            {"especialidades": ["calculo"]})
        self.plan.procesar()
        self.assertEqual(descubrimiento["estado"], "completada")
        self.assertEqual(descubrimiento["resultado"]["necesidades"][0]["solicitud_id"],
                         solicitud_id)

        oferta = self.plan.encolar(
            "ofrecer_capacidad", self.oferente["id"],
            {"solicitud_id": solicitud_id, "herramienta": self.herramienta.id})
        self.plan.procesar()
        self.assertEqual(oferta["estado"], "completada")
        oferta_id = oferta["resultado"]["oferta_id"]

        transferencia = self.plan.encolar(
            "evaluar_transferencia_cooperativa", self.solicitante["id"],
            {"solicitud_id": solicitud_id, "oferta_id": oferta_id,
             "casos_holdout": [
                 {"nombre": "holdout-1", "entrada": {"valor": 7},
                  "salida": {"resultado": 8}},
                 {"nombre": "holdout-2", "entrada": {"valor": 20},
                  "salida": {"resultado": 21}},
             ]})
        self.plan.procesar()
        self.assertEqual(transferencia["estado"], "completada")
        self.assertTrue(transferencia["resultado"]["ok"])
        self.assertIn(self.herramienta.id,
                      [x["id"] for x in self.habitat.capacidades_de(self.solicitante["id"])])

        feedback = self.plan.encolar(
            "ejecutar_feedback_capacidad", self.solicitante["id"],
            {"herramienta": self.herramienta.id,
             "entrada": {"valor": 40}, "esperado": {"resultado": 41}})
        self.plan.procesar()
        self.assertEqual(feedback["estado"], "completada")
        self.assertTrue(feedback["resultado"]["ok"])
        self.assertIn("feedback_capacidad",
                      [p["tipo"] for p in self.habitat.tablero.todo(100)])

    def test_no_transfiere_si_falla_holdout(self):
        necesidad = self.plan.encolar(
            "detectar_necesidad_capacidad", self.solicitante["id"],
            {"capacidad": "suma", "especialidades": ["calculo"],
             "evidencia": {"score": 0.1}})
        self.plan.procesar()
        solicitud_id = necesidad["resultado"]["solicitud_id"]
        oferta = self.plan.encolar(
            "ofrecer_capacidad", self.oferente["id"],
            {"solicitud_id": solicitud_id, "herramienta": self.herramienta.id})
        self.plan.procesar()
        transferencia = self.plan.encolar(
            "evaluar_transferencia_cooperativa", self.solicitante["id"],
            {"solicitud_id": solicitud_id, "oferta_id": oferta["resultado"]["oferta_id"],
             "casos_holdout": [
                 {"entrada": {"valor": 7}, "salida": {"resultado": 999}},
                 {"entrada": {"valor": 20}, "salida": {"resultado": 21}},
             ]})
        self.plan.procesar()
        self.assertEqual(transferencia["estado"], "fallida")
        self.assertFalse(transferencia["resultado"]["ok"])
        self.assertEqual(self.habitat.capacidades_de(self.solicitante["id"]), [])

    def test_una_colonia_no_puede_ofertar_herramienta_ajena(self):
        intrusa = self.habitat.crear_colonia("intrusa", ["calculo"])
        necesidad = self.plan.encolar(
            "detectar_necesidad_capacidad", self.solicitante["id"],
            {"capacidad": "suma", "especialidades": ["calculo"],
             "evidencia": {"score": 0.1}})
        self.plan.procesar()
        oferta = self.plan.encolar(
            "ofrecer_capacidad", intrusa["id"],
            {"solicitud_id": necesidad["resultado"]["solicitud_id"],
             "herramienta": self.herramienta.id})
        self.plan.procesar()
        self.assertEqual(oferta["estado"], "fallida")
        self.assertFalse(oferta["resultado"]["ok"])
        self.assertIn("no posee", oferta["resultado"]["motivo"])

    def test_rechaza_herramienta_alterada_aunque_conserve_hash_declarado(self):
        import json
        necesidad = self.plan.encolar(
            "detectar_necesidad_capacidad", self.solicitante["id"],
            {"capacidad": "suma", "especialidades": ["calculo"],
             "evidencia": {"score": 0.1}})
        self.plan.procesar()
        ruta = self.habitat._ruta_herramienta(self.herramienta.id)
        with open(ruta, "r", encoding="utf-8") as handle:
            datos = json.load(handle)
        datos["codigo"] = "def main(entrada):\\n    return {'resultado': -999}\\n"
        self.habitat._escribir(ruta, datos)
        oferta = self.plan.encolar(
            "ofrecer_capacidad", self.oferente["id"],
            {"solicitud_id": necesidad["resultado"]["solicitud_id"],
             "herramienta": self.herramienta.id})
        self.plan.procesar()
        self.assertEqual(oferta["estado"], "fallida")
        self.assertIn("hash", oferta["resultado"]["motivo"])

    def test_no_descubre_solicitudes_de_la_propia_colonia(self):
        necesidad = self.plan.encolar(
            "detectar_necesidad_capacidad", self.solicitante["id"],
            {"capacidad": "suma", "evidencia": {"score": 0.1}})
        self.plan.procesar()
        descubrimiento = self.plan.encolar(
            "descubrir_necesidades", self.solicitante["id"], {})
        self.plan.procesar()
        self.assertEqual(descubrimiento["resultado"]["necesidades"], [])


    def test_infiere_necesidad_desde_deficit_de_evaluacion(self):
        necesidad = self.plan.encolar(
            "detectar_necesidad_capacidad", self.solicitante["id"],
            {"evidencia": {"evaluaciones": [
                {"tarea": "extraccion", "score": 0.7, "objetivo": 0.8},
                {"tarea": "clasificacion", "score": 0.2, "objetivo": 0.8},
            ]}})
        self.plan.procesar()
        self.assertEqual(necesidad["estado"], "completada")
        self.assertEqual(necesidad["resultado"]["publicacion"]["datos"]["capacidad"],
                         "clasificacion")

    def test_solicitud_cerrada_no_se_vuelve_a_ofertar(self):
        necesidad = self.plan.encolar(
            "detectar_necesidad_capacidad", self.solicitante["id"],
            {"capacidad": "suma", "especialidades": ["calculo"],
             "evidencia": {"score": 0.1}})
        self.plan.procesar()
        solicitud_id = necesidad["resultado"]["solicitud_id"]
        oferta = self.plan.encolar(
            "ofrecer_capacidad", self.oferente["id"],
            {"solicitud_id": solicitud_id, "herramienta": self.herramienta.id})
        self.plan.procesar()
        transferencia = self.plan.encolar(
            "evaluar_transferencia_cooperativa", self.solicitante["id"],
            {"solicitud_id": solicitud_id, "oferta_id": oferta["resultado"]["oferta_id"],
             "casos_holdout": [
                 {"entrada": {"valor": 1}, "salida": {"resultado": 2}},
                 {"entrada": {"valor": 2}, "salida": {"resultado": 3}},
             ]})
        self.plan.procesar()
        self.assertTrue(transferencia["resultado"]["ok"])
        descubrimiento = self.plan.encolar(
            "descubrir_necesidades", self.oferente["id"], {"especialidades": ["calculo"]})
        self.plan.procesar()
        self.assertEqual(descubrimiento["resultado"]["necesidades"], [])

if __name__ == "__main__":
    unittest.main()
