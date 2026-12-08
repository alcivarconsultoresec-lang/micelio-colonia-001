"""Pruebas de la capa de proveedores de IA intercambiables (MICELIO v4).

Comprueban el contrato económico y de fallo:

* sin red autorizada solo está disponible el proveedor determinista;
* la cadena por defecto es determinista y no abre sockets;
* un proveedor caído se registra y el resultado se marca ``degraded``;
* en modo estricto el fallo se propaga en lugar de silenciarse.
"""

import os
import unittest

from micelio.brain import HybridBrain
from micelio.providers import (
    DeterministicProvider,
    Provider,
    ProviderError,
    build_chain,
    probe_all,
)


class FailingProvider(Provider):
    name = "fallando"
    model = "no-existe"

    def available(self):
        return False, "siempre falla"

    def generate(self, prompt, genome):
        raise ProviderError("fallo simulado")


class TestProviders(unittest.TestCase):
    def test_determinista_siempre_disponible(self):
        provider = DeterministicProvider()
        available, reason = provider.available()
        self.assertTrue(available)
        self.assertIn("sin red", reason)
        self.assertEqual(provider.cost_per_1k_tokens, 0.0)

    def test_probe_sin_red_no_intenta_red(self):
        report = probe_all(allow_network=False)
        names = [item["provider"] for item in report]
        self.assertIn("deterministic", names)
        for item in report:
            if item["requires_network"]:
                self.assertFalse(item["available"])
                self.assertIn("red no autorizada", item["reason"])
        determinista = [i for i in report if i["provider"] == "deterministic"][0]
        self.assertTrue(determinista["available"])

    def test_cadena_por_defecto_es_solo_local(self):
        chain = build_chain(allow_network=False)
        self.assertEqual([p.name for p in chain], ["deterministic"])

    def test_cadena_preferida_desconocida_falla(self):
        with self.assertRaises(ProviderError):
            build_chain(preferred="modelo-inventado", allow_network=False)

    def test_hybrid_brain_genera_sin_degradar(self):
        brain = HybridBrain()
        result = brain.generate("prompt de prueba", {"estrategia": {"temperatura": 0.5}})
        self.assertEqual(result["provider"], "deterministic")
        self.assertFalse(result["degraded"])
        self.assertTrue(result["texto"])
        self.assertGreater(result["usage"]["completion_tokens"], 0)
        self.assertEqual(brain.last_provider, "deterministic")

    def test_fallo_de_proveedor_se_registra_y_degrada(self):
        brain = HybridBrain()
        brain.chain = [FailingProvider(), DeterministicProvider()]
        result = brain.generate("prompt", {})
        self.assertTrue(result["degraded"])
        self.assertEqual(result["attempts"][0]["provider"], "fallando")
        self.assertEqual(result["provider"], "deterministic")

    def test_modo_estricto_propaga_el_fallo(self):
        brain = HybridBrain(strict=True)
        brain.chain = [FailingProvider()]
        with self.assertRaises(ProviderError):
            brain.generate("prompt", {})

    def test_resultado_no_expone_secretos(self):
        os.environ["MICELIO_OPENAI_KEY"] = "clave-secreta-de-prueba"
        try:
            brain = HybridBrain(allow_network=False)
            result = brain.generate("prompt", {})
        finally:
            os.environ.pop("MICELIO_OPENAI_KEY", None)
        serialized = str(result)
        self.assertNotIn("clave-secreta-de-prueba", serialized)


if __name__ == "__main__":
    unittest.main()
