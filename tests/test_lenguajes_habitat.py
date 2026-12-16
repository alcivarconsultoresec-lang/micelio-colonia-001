"""Integración persistente de microlenguajes en el hábitat y sus misiones."""
import os
import shutil
import unittest

from micelio.habitat import Habitat, Planificador


BASE = os.path.join(".test-tmp", "microlenguajes-habitat")


def paquete_a():
    return {
        "schema_version": 1,
        "language_id": "espora-contable",
        "version": 1,
        "rules": {
            "⟐": {"opcode": "get"},
            "∿": {"opcode": "number"},
            "✣": {"opcode": "multiply"},
            "⊕": {"opcode": "add"},
        },
        "program": [
            {"rule": "⟐", "args": {"path": "pedido.unidades"}},
            {"rule": "∿", "args": {}},
            {"rule": "✣", "args": {"value": 2}},
            {"rule": "⊕", "args": {"value": 1}},
        ],
    }


class TestMicrolenguajeEnHabitat(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(BASE, ignore_errors=True)
        os.makedirs(BASE, exist_ok=True)
        self.habitat = Habitat(os.path.join(BASE, "habitat"), "habitat-lenguajes")
        self.plan = Planificador(self.habitat)
        self.emisora = self.habitat.crear_colonia("emisora", ["representacion"])
        self.receptora = self.habitat.crear_colonia("receptora", ["aprendizaje"])

    def test_descubre_sin_identificar_emisora_importa_y_ejecuta(self):
        publicar = self.plan.encolar(
            "publicar_microlenguaje", self.emisora["id"],
            {"paquete": paquete_a()},
        )
        self.plan.procesar()
        self.assertEqual(publicar["estado"], "completada")
        huella = publicar["resultado"]["fingerprint"]

        # La receptora no recibe ID de emisora ni nombre de proveedor.
        descubrir = self.plan.encolar(
            "descubrir_microlenguaje", self.receptora["id"],
            {"consulta": "espora-contable", "importar": True},
        )
        self.plan.procesar()
        self.assertEqual(descubrir["estado"], "completada")
        resultado = descubrir["resultado"]
        self.assertEqual(len(resultado["descubiertos"]), 1)
        self.assertEqual(len(resultado["importados"]), 1)
        self.assertEqual(resultado["importados"][0]["fingerprint"], huella)
        self.assertEqual(resultado["importados"][0]["origen"], self.emisora["id"])

        ejecutar = self.plan.encolar(
            "ejecutar_microlenguaje", self.receptora["id"],
            {"fingerprint": huella,
             "contexto": {"pedido": {"unidades": "7"}, "caso": "NUEVO-77"}},
        )
        self.plan.procesar()
        self.assertEqual(ejecutar["estado"], "completada")
        self.assertEqual(ejecutar["resultado"]["salida"], 15)

    def test_receptora_reutiliza_lenguaje_tras_reinicio(self):
        self.plan.encolar(
            "publicar_microlenguaje", self.emisora["id"],
            {"paquete": paquete_a()},
        )
        self.plan.procesar()
        descubrir = self.plan.encolar(
            "descubrir_microlenguaje", self.receptora["id"],
            {"consulta": "espora-contable", "importar": True},
        )
        self.plan.procesar()
        huella = descubrir["resultado"]["importados"][0]["fingerprint"]

        # Nueva instancia del runtime: solo se conserva el disco del hábitat.
        habitat_reiniciado = Habitat(os.path.join(BASE, "habitat"), "habitat-lenguajes")
        plan_reiniciado = Planificador(habitat_reiniciado)
        mision = plan_reiniciado.encolar(
            "ejecutar_microlenguaje", self.receptora["id"],
            {"fingerprint": huella,
             "contexto": {"pedido": {"unidades": 11}}},
        )
        plan_reiniciado.procesar()
        self.assertEqual(mision["estado"], "completada")
        self.assertEqual(mision["resultado"]["salida"], 23)

        memoria = habitat_reiniciado._memoria(self.receptora["id"])
        self.assertTrue(any(x.get("fingerprint") == huella
                            for x in memoria.get("lenguajes", [])))
        eventos = [x["tipo"] for x in habitat_reiniciado.eventos()]
        self.assertIn("microlenguaje_importado", eventos)
        self.assertIn("microlenguaje_ejecutado", eventos)

    def test_busqueda_no_devuelve_paquetes_de_otra_categoria(self):
        self.plan.encolar(
            "publicar_microlenguaje", self.emisora["id"],
            {"paquete": paquete_a()},
        )
        self.plan.procesar()
        from micelio.habitat import lenguajes
        self.assertEqual(
            lenguajes.descubrir(self.habitat, self.receptora["id"],
                                consulta="lenguaje-inexistente"),
            [],
        )


if __name__ == "__main__":
    unittest.main()
