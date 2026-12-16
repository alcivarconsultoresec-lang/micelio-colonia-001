"""Pruebas del cliente de OpenRouter que no tocan la red.

Regla de la misión: solo modelos gratuitos, clave desde el entorno, catálogo
cacheado y ninguna ruta de pago. Las pruebas de red se hacen manualmente con
``python -m micelio.openrouter --probe``; aquí se verifica lo determinista.
"""

import json
import os
import time
import unittest

from micelio import openrouter
from micelio.providers import OpenRouterProvider

try:
    from .helpers import RUNTIME_DIR, fresh_dir
except ImportError:  # discover -s tests
    from helpers import RUNTIME_DIR, fresh_dir


class TestFreeOnly(unittest.TestCase):
    def test_modelo_gratuito_se_reconoce(self):
        self.assertTrue(openrouter._is_free({"pricing": {"prompt": "0", "completion": "0"}}))
        self.assertTrue(openrouter._is_free({"pricing": {"prompt": "0.0", "completion": "0.0"}}))

    def test_modelo_de_pago_se_rechaza(self):
        self.assertFalse(openrouter._is_free({"pricing": {"prompt": "0.000001", "completion": "0"}}))
        self.assertFalse(openrouter._is_free({"pricing": {"prompt": "0", "completion": "0.5"}}))
        self.assertFalse(openrouter._is_free({"pricing": {}}))

    def test_solo_salida_texto(self):
        self.assertTrue(openrouter._is_text_output({"architecture": {"modality": "text->text"}}))
        self.assertFalse(openrouter._is_text_output({"architecture": {"modality": "text->audio"}}))

    def test_preferidos_quedan_primero(self):
        modelos = [
            {"id": "zzz/modelo:free", "context_length": 999999},
            {"id": "openrouter/free", "context_length": 200000},
            {"id": "nvidia/nemotron-3-ultra-550b-a55b:free", "context_length": 200000},
            {"id": "recursive/flint-v1.1:free", "context_length": 32000},
        ]
        modelos.sort(key=openrouter._rank)
        self.assertEqual(modelos[0]["id"], "recursive/flint-v1.1:free")
        self.assertLess(
            openrouter._rank({"id": "recursive/flint-v1.1:free"}),
            openrouter._rank({"id": "openrouter/free"}))


class TestSinClave(unittest.TestCase):
    def test_proveedor_no_disponible_sin_clave(self):
        previa = os.environ.pop("OPENROUTER_API_KEY", None)
        try:
            disponible, motivo = OpenRouterProvider().available()
            self.assertFalse(disponible)
            self.assertIn("no definida", motivo)
        finally:
            if previa is not None:
                os.environ["OPENROUTER_API_KEY"] = previa

    def test_health_falla_sin_clave(self):
        previa = os.environ.pop("OPENROUTER_API_KEY", None)
        try:
            self.assertFalse(openrouter.health()["ok"])
        finally:
            if previa is not None:
                os.environ["OPENROUTER_API_KEY"] = previa


class TestCatalogoCacheado(unittest.TestCase):
    def test_catalogo_vigente_no_llama_a_red(self):
        repo = fresh_dir("or-cache-")
        os.makedirs(os.path.join(repo, "data"), exist_ok=True)
        payload = {
            "fetched_at": time.time(),
            "total_models": 3,
            # Simula un catálogo cacheado con el orden antiguo.
            "free_models": [
                {"id": "openrouter/free", "context_length": 200000},
                {"id": "nvidia/nemotron-3-ultra-550b-a55b:free", "context_length": 1000000},
                {"id": "recursive/flint-v1.1:free", "context_length": 262144},
            ],
        }
        with open(os.path.join(repo, "data", "openrouter_catalog.json"), "w", encoding="utf-8") as handle:
            json.dump(payload, handle)
        obtenido = openrouter.catalog(repo_dir=repo, refresh=False)
        self.assertEqual(obtenido["free_models"][0]["id"], "openrouter/free")
        self.assertEqual(
            openrouter.choose_models(repo_dir=repo, limit=3),
            ["recursive/flint-v1.1:free", "openrouter/free",
             "nvidia/nemotron-3-ultra-550b-a55b:free"])


if __name__ == "__main__":
    unittest.main()
