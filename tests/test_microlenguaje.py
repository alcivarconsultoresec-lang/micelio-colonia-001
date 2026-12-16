"""Pruebas de transferencia de un microlenguaje desconocido."""

import json
import unittest

from micelio.habitat.microlenguaje import ErrorMicrolenguaje, Microlenguaje


def paquete_creado_por_colonia_a():
    # Los nombres de reglas son convenciones privadas de A.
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


class TestMicrolenguajeTransferencia(unittest.TestCase):
    def test_receptora_aprende_alias_desconocidos_y_ejecuta_caso_nuevo(self):
        # B no recibe código Python ni una tabla de alias preinstalada:
        # importa el paquete de lenguaje creado por A.
        paquete = paquete_creado_por_colonia_a()
        receptora = Microlenguaje.cargar(json.dumps(paquete, ensure_ascii=False))

        resultado = receptora.ejecutar({
            "pedido": {"unidades": "7"},
            "referencia": "CASO-NUEVO-91",
        })

        self.assertEqual(resultado, 15)
        self.assertEqual(receptora.package["language_id"], "espora-contable")

    def test_lenguaje_se_puede_persistir_y_recuperar(self):
        primera = Microlenguaje(paquete_creado_por_colonia_a())
        paquete_transferido = primera.exportar()
        huella = paquete_transferido["fingerprint"]

        segunda = Microlenguaje.cargar(paquete_transferido)
        self.assertEqual(segunda.fingerprint, huella)
        self.assertEqual(
            segunda.ejecutar({"pedido": {"unidades": 4}}),
            9,
        )

    def test_rechaza_paquete_alterado_despues_de_firmar(self):
        paquete = Microlenguaje(paquete_creado_por_colonia_a()).exportar()
        paquete["program"][0]["args"]["path"] = "pedido.precio"
        with self.assertRaises(ErrorMicrolenguaje):
            Microlenguaje.cargar(paquete)

    def test_rechaza_operador_arbitrario(self):
        paquete = paquete_creado_por_colonia_a()
        paquete["rules"]["☠"] = {"opcode": "__import__"}
        paquete["program"].append({"rule": "☠", "args": {}})
        with self.assertRaises(ErrorMicrolenguaje):
            Microlenguaje(paquete)

    def test_rechaza_argumentos_no_declarados(self):
        paquete = paquete_creado_por_colonia_a()
        paquete["program"][0]["args"]["codigo"] = "print(1)"
        with self.assertRaises(ErrorMicrolenguaje):
            Microlenguaje(paquete)

    def test_rechaza_regla_ausente(self):
        paquete = paquete_creado_por_colonia_a()
        paquete["program"][0]["rule"] = "no-existe"
        with self.assertRaises(ErrorMicrolenguaje):
            Microlenguaje(paquete)

    def test_rechaza_contexto_incompatible(self):
        lenguaje = Microlenguaje(paquete_creado_por_colonia_a())
        with self.assertRaises(ErrorMicrolenguaje):
            lenguaje.ejecutar({"pedido": {"otra_cosa": 7}})


if __name__ == "__main__":
    unittest.main()
