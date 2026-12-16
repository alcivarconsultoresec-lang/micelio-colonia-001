"""Regression tests for provider failover in external capability acquisition."""
import os
import unittest
from unittest.mock import Mock, patch

from micelio import externo
from micelio.habitat import adquisicion


class TestProviderFailover(unittest.TestCase):
    def test_deepseek_402_falls_through_to_openrouter(self):
        env = {"MICELIO_ALLOW_NETWORK": "1", "DEEPSEEK_API_KEY": "test-deepseek",
               "OPENROUTER_API_KEY": "test-openrouter"}
        with patch.dict(os.environ, env, clear=True), \
             patch.object(externo, "_consultar_deepseek",
                          side_effect=externo.ProveedorError("deepseek HTTP 402 insufficient balance")), \
             patch("micelio.openrouter.chat_with_fallback",
                   return_value={"texto": "respuesta", "modelo": "free-model",
                                 "attempts": [{"model": "free-model", "error": "429 previo"}]}) as router, \
             patch.object(externo, "_consultar_gemini") as gemini:
            result = externo._consultar("prompt")
        self.assertEqual(result["proveedor"], "openrouter")
        self.assertEqual([x["proveedor"] for x in result["provider_attempts"]],
                         ["deepseek", "openrouter"])
        self.assertFalse(result["provider_attempts"][0]["ok"])
        self.assertTrue(result["provider_attempts"][1]["ok"])
        self.assertEqual(result["provider_attempts"][1]["model_attempts"][0]["model"], "free-model")
        router.assert_called_once()
        gemini.assert_not_called()

    def test_openrouter_falls_through_to_gemini_if_unavailable(self):
        env = {"MICELIO_ALLOW_NETWORK": "1", "OPENROUTER_API_KEY": "test-openrouter",
               "GEMINI_API_KEY": "test-gemini"}
        with patch.dict(os.environ, env, clear=True), \
             patch("micelio.openrouter.chat_with_fallback",
                   side_effect=externo.ProveedorError("OpenRouter 429 quota")), \
             patch.object(externo, "_consultar_gemini",
                          return_value={"texto": "respuesta", "modelo": "gemini-test",
                                        "proveedor": "gemini"}) as gemini:
            result = externo._consultar("prompt")
        self.assertEqual(result["proveedor"], "gemini")
        self.assertEqual([x["proveedor"] for x in result["provider_attempts"]],
                         ["openrouter", "gemini"])
        self.assertFalse(result["provider_attempts"][0]["ok"])
        self.assertTrue(result["provider_attempts"][1]["ok"])
        gemini.assert_called_once()

    def test_acquisition_does_not_pin_deepseek(self):
        consult = Mock(side_effect=RuntimeError("stop after route assertion"))
        with self.assertRaises(RuntimeError):
            adquisicion.adquirir_externo(consult)
        consult.assert_called_once_with(adquisicion.PROMPT)


if __name__ == "__main__":
    unittest.main()
