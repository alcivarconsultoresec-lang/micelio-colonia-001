"""Pruebas de hábitat y continuidad (Objetivos 3 y 4 de la orden nocturna)."""

import json
import os
import unittest

from micelio import continuidad, habitat

try:
    from .helpers import fresh_dir
except ImportError:  # discover -s tests
    from helpers import fresh_dir


class TestHabitat(unittest.TestCase):
    def test_detecta_sin_red_y_sigue_viable(self):
        base = fresh_dir("hab-")
        informe = habitat.detectar(base=base, probar_red=False)
        self.assertTrue(informe["escritura"]["ok"])
        self.assertFalse(informe["red"]["ok"])
        self.assertTrue(informe["viable"])
        self.assertGreaterEqual(informe["presupuesto_recomendado"]["generaciones"], 1)
        self.assertIn("deterministic", informe["proveedores_disponibles"])

    def test_seleccionar_apaga_consultas_sin_red(self):
        base = fresh_dir("hab-sel-")
        informe = habitat.detectar(base=base, probar_red=False)
        config = {"poblacion": 99, "generaciones": 99, "consultar": True}
        ajustada = habitat.seleccionar(config, informe)
        self.assertFalse(ajustada["consultar"])
        self.assertLessEqual(ajustada["poblacion"], 12)
        self.assertIn("motivo_ajuste", ajustada)

    def test_seleccionar_sin_escritura_detiene(self):
        config = {"poblacion": 8, "generaciones": 8, "consultar": False}
        informe = {"presupuesto_recomendado": {"generaciones": 8, "poblacion": 8},
                   "red": {"ok": False}, "escritura": {"ok": False}, "viable": False}
        self.assertEqual(habitat.seleccionar(config, informe)["generaciones"], 0)

    def test_vigilar_detecta_perdida_de_red(self):
        previo = {"red": {"ok": True}, "escritura": {"ok": True},
                  "proveedores_disponibles": ["deterministic", "openrouter"], "viable": True}
        actual = {"red": {"ok": False}, "escritura": {"ok": True},
                  "proveedores_disponibles": ["deterministic"], "viable": True}
        informe = habitat.vigilar(previo, actual)
        self.assertTrue(informe["degradado"])
        self.assertIn("perdida de red", informe["cambios"])
        self.assertIn("proveedores perdidos", " ".join(informe["cambios"]))

    def test_vigilar_sin_cambios(self):
        igual = {"red": {"ok": True}, "escritura": {"ok": True},
                 "proveedores_disponibles": ["deterministic"], "viable": True}
        self.assertFalse(habitat.vigilar(igual, dict(igual))["degradado"])


class TestContinuidad(unittest.TestCase):
    def _estado(self, directorio, generacion=4):
        os.makedirs(directorio, exist_ok=True)
        ruta = os.path.join(directorio, "estado.json")
        with open(ruta, "w", encoding="utf-8") as handle:
            json.dump({"version": "5.0", "generacion": generacion,
                       "poblacion": [{"id": "e_1", "capacidades": ["clasificacion"]}]}, handle)
        return ruta

    def test_exportar_e_importar_conserva_estado(self):
        origen = fresh_dir("cont-a-")
        destino = fresh_dir("cont-b-")
        estado = self._estado(origen, generacion=7)
        paquete = continuidad.exportar(estado, destino, origen="test", commit="abc123")
        self.assertTrue(paquete["ok"])
        self.assertEqual(paquete["generacion"], 7)

        restaurado = os.path.join(origen, "restaurado.json")
        resultado = continuidad.importar(paquete["paquete"], restaurado)
        self.assertTrue(resultado["ok"])
        self.assertEqual(resultado["generacion"], 7)
        with open(restaurado, encoding="utf-8") as handle:
            self.assertEqual(json.load(handle)["generacion"], 7)

    def test_paquete_corrupto_se_rechaza(self):
        origen = fresh_dir("cont-c-")
        destino = fresh_dir("cont-d-")
        estado = self._estado(origen)
        paquete = continuidad.exportar(estado, destino)
        ruta = paquete["paquete"]
        with open(ruta, encoding="utf-8") as handle:
            datos = json.load(handle)
        datos["estado"]["generacion"] = 999  # manipulado sin actualizar el hash
        with open(ruta, "w", encoding="utf-8") as handle:
            json.dump(datos, handle)
        resultado = continuidad.importar(ruta, os.path.join(origen, "restaurado.json"))
        self.assertFalse(resultado["ok"])
        self.assertIn("hash", resultado["motivo"])

    def test_reanudar_sin_nada_informa(self):
        base = fresh_dir("cont-e-")
        resultado = continuidad.reanudar(base=base, candidatos=())
        self.assertFalse(resultado["ok"])
        self.assertIn("motivo", resultado)

    def test_historial_lista_paquetes(self):
        directorio = fresh_dir("cont-h-")
        origen = fresh_dir("cont-i-")
        estado = self._estado(origen, generacion=3)
        continuidad.exportar(estado, directorio)
        lista = continuidad.historial(directorio)
        self.assertGreaterEqual(len(lista), 1)
        self.assertEqual(lista[0]["generacion"], 3)


if __name__ == "__main__":
    unittest.main()
