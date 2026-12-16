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



def paquete_margen_base():
    return {
        "schema_version": 1, "language_id": "espora-margen", "version": 1,
        "rules": {
            "¤": {"opcode": "get"},
            "№": {"opcode": "number"},
            "×": {"opcode": "multiply"},
        },
        "program": [
            {"rule": "¤", "args": {"path": "pedido.total"}},
            {"rule": "№", "args": {}},
            {"rule": "×", "args": {"value": "1.19"}},
        ],
    }


def extension_margen_redondeo():
    base = paquete_margen_base()
    return {
        **base,
        "version": 2,
        "rules": {**base["rules"], "≈": {"opcode": "round"}},
        "program": base["program"] + [
            {"rule": "≈", "args": {"digits": 2}},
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

    def test_receptora_extiende_valida_y_tercera_colonia_reutiliza(self):
        emisora = self.habitat.crear_colonia("emisora-margen", ["calculo"])
        receptora = self.habitat.crear_colonia("receptora-margen", ["aprendizaje"])
        tercera = self.habitat.crear_colonia("tercera-margen", ["aplicacion"])

        publicar = self.plan.encolar(
            "publicar_microlenguaje", emisora["id"],
            {"paquete": paquete_margen_base()},
        )
        self.plan.procesar()
        huella_base = publicar["resultado"]["fingerprint"]

        descubrir_base = self.plan.encolar(
            "descubrir_microlenguaje", receptora["id"],
            {"consulta": "espora-margen", "limite": 1, "importar": True},
        )
        self.plan.procesar()
        self.assertEqual(descubrir_base["estado"], "completada")
        self.assertEqual(descubrir_base["resultado"]["importados"][0]["fingerprint"],
                         huella_base)

        # B infiere la operación y precisión a partir de ejemplos.
        # Los casos holdout son distintos y no intervienen en la inferencia.
        ejemplos = [
            {"contexto": {"pedido": {"total": "12.345"}}, "esperado": 14.69},
            {"contexto": {"pedido": {"total": "3.333"}}, "esperado": 3.97},
        ]
        holdout = [
            {"contexto": {"pedido": {"total": "1.005"}}, "esperado": 1.2},
            {"contexto": {"pedido": {"total": "8.765"}}, "esperado": 10.43},
        ]
        propuesta = self.plan.encolar(
            "inferir_extension_microlenguaje", receptora["id"],
            {"huella_base": huella_base,
             "ejemplos": ejemplos,
             "casos_validacion": holdout},
        )
        self.plan.procesar()
        self.assertEqual(propuesta["estado"], "completada")
        resultado_propuesta = propuesta["resultado"]
        self.assertEqual(resultado_propuesta["casos_superados"], 2)
        self.assertEqual(resultado_propuesta["inferencia"]["operador"], "round")
        self.assertEqual(resultado_propuesta["inferencia"]["decimales"], 2)
        self.assertEqual(resultado_propuesta["version"], 2)
        self.assertEqual(resultado_propuesta["extension_of"], huella_base)

        # La tercera colonia no recibe identidad de la receptora ni su archivo.
        descubrir_extension = self.plan.encolar(
            "descubrir_microlenguaje", tercera["id"],
            {"consulta": "espora-margen", "limite": 1, "importar": True},
        )
        self.plan.procesar()
        self.assertEqual(descubrir_extension["estado"], "completada")
        importado = descubrir_extension["resultado"]["importados"][0]
        self.assertEqual(importado["fingerprint"], resultado_propuesta["fingerprint"])

        ejecutar = self.plan.encolar(
            "ejecutar_microlenguaje", tercera["id"],
            {"fingerprint": importado["fingerprint"],
             "contexto": {"pedido": {"total": "8.765"}}},
        )
        self.plan.procesar()
        self.assertEqual(ejecutar["estado"], "completada")
        self.assertEqual(ejecutar["resultado"]["salida"], 10.43)

    def test_extension_que_no_supera_validacion_no_se_publica(self):
        from micelio.habitat import lenguajes
        emisora = self.habitat.crear_colonia("emisora-rechazo", ["calculo"])
        receptora = self.habitat.crear_colonia("receptora-rechazo", ["aprendizaje"])
        base = lenguajes.Microlenguaje(paquete_margen_base())
        lenguajes.publicar(self.habitat, emisora["id"], base)
        hallazgo = lenguajes.descubrir(
            self.habitat, receptora["id"], "espora-margen", limite=1)[0]
        lenguajes.importar(self.habitat, receptora["id"], hallazgo)
        antes = len(self.habitat.tablero.todo(limite=1000))
        with self.assertRaises(ValueError):
            lenguajes.proponer_extension(
                self.habitat, receptora["id"], base.fingerprint,
                extension_margen_redondeo(),
                [{"contexto": {"pedido": {"total": "12.345"}},
                  "esperado": 999}],
            )
        despues = len(self.habitat.tablero.todo(limite=1000))
        self.assertEqual(despues, antes)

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
