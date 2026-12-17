"""Pruebas del protocolo de misión MICELIO-3Y."""
import unittest

from experimentos import micelio_3y


class TestHitosAnuales(unittest.TestCase):
    def test_no_inventa_anos_que_el_piloto_no_alcanzo(self):
        historial = [
            {"generacion": 1, "colonias": 1, "habitats_ocupados": ["cuenca"]},
            {"generacion": 4, "colonias": 2, "habitats_ocupados": ["cuenca", "ladera"]},
        ]
        self.assertEqual(micelio_3y._hitos_anuales(historial, 2), [])

    def test_hito_se_toma_del_motor_en_el_cierre_del_ano(self):
        historial = [
            {"generacion": 8759, "colonias": 2, "habitats_ocupados": ["cuenca"]},
            {"generacion": 8760, "colonias": 3, "habitats_ocupados": ["cuenca", "ladera"],
             "fundaciones": 1, "extinciones": 0, "transferencias_ecologicas": 2,
             "tareas_mundo": 15, "aptitud_media": 0.75},
        ]
        hitos = micelio_3y._hitos_anuales(historial, 24)
        self.assertEqual(len(hitos), 1)
        self.assertEqual(hitos[0]["ano"], 1)
        self.assertEqual(hitos[0]["colonias_vivas"], 3)
        self.assertEqual(hitos[0]["transferencias_ecologicas_acumuladas"], 2)


class TestComposicionControl(unittest.TestCase):
    def test_herramienta_compuesta_ejecutable_y_validada(self):
        resultado = micelio_3y._verificar_composicion_control()
        self.assertTrue(resultado["verificacion"]["ok"])
        self.assertEqual(len(resultado["dependencias"]), 2)
        self.assertIn("no demuestra", resultado["atribucion"])


if __name__ == "__main__":
    unittest.main()
