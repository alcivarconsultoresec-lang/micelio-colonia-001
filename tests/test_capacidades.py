"""Orden 5: capacidades ejecutables, validacion, versiones y transferencia."""

import json
import os
import shutil
import unittest

from micelio.capacidades.sistema import RegistroCapacidades, dashboard

PROC = "def aplicar(entrada):\n    return entrada * 2\n"
PRUEBAS = [{"entrada": 2, "esperado": 4}, {"entrada": 5, "esperado": 10}]


class CapacidadesTests(unittest.TestCase):
    def setUp(self):
        self.raiz = os.path.join(".test-tmp", "capacidades")
        shutil.rmtree(self.raiz, ignore_errors=True)
        os.makedirs(self.raiz, exist_ok=True)
        self.ruta = os.path.join(self.raiz, "registro.json")

    def test_adquiere_y_persiste_capacidad_validada(self):
        r = RegistroCapacidades(self.ruta, "espora-1")
        cap, v = r.adquirir("doblar", "duplica", "analisis", "necesito doble",
                            PROC, PRUEBAS)
        self.assertTrue(v["validacion"]["pasa"])
        self.assertEqual(cap["estado"], "validada")
        r2 = RegistroCapacidades(self.ruta, "espora-1")
        self.assertIn("doblar", r2.datos["capacidades"])
        self.assertEqual(r2.ejecutar("doblar", 3), 6)

    def test_capacidad_invalida_no_se_valida(self):
        r = RegistroCapacidades(self.ruta, "espora-1")
        cap, v = r.adquirir("malo", "falla", "analisis", "x",
                            "def aplicar(entrada):\n    return entrada\n", PRUEBAS)
        self.assertFalse(v["validacion"]["pasa"])
        self.assertEqual(cap["estado"], "experimental")

    def test_version_solo_mejora_si_supera(self):
        r = RegistroCapacidades(self.ruta, "espora-1")
        r.adquirir("doblar", "duplica", "analisis", "x", PROC, PRUEBAS)
        rechazo = r.proponer_version(
            "doblar", "def aplicar(entrada):\n    return entrada * 2 + 1\n",
            [{"entrada": 2, "esperado": 5}],
            lambda p: 3.0 if "* 3" in p else 1.0, "peor")
        self.assertFalse(rechazo["aceptada"])
        self.assertEqual(r.datos["capacidades"]["doblar"]["actual"], 0)
        aceptado = r.proponer_version(
            "doblar", "def aplicar(entrada):\n    return entrada * 3\n",
            [{"entrada": 2, "esperado": 6}],
            lambda p: 3.0 if "* 3" in p else 1.0, "mejor")
        self.assertTrue(aceptado["aceptada"])

    def test_composicion_y_transferencia(self):
        r = RegistroCapacidades(self.ruta, "espora-1")
        r.adquirir("doblar", "duplica", "analisis", "x", PROC, PRUEBAS)
        r.adquirir("sumar_uno", "suma", "analisis", "x",
                   "def aplicar(entrada):\n    return entrada + 1\n",
                   [{"entrada": 1, "esperado": 2}])
        r.componer("doble_mas_uno", ["doblar", "sumar_uno"], "composicion",
                   [{"entrada": 2, "esperado": 5}])
        paquete = r.exportar("doble_mas_uno")
        receptora = RegistroCapacidades(os.path.join(self.raiz, "r2.json"), "espora-2")
        resultado = receptora.importar(paquete)
        self.assertTrue(resultado["validada_en_destino"])
        dashboard(os.path.join(self.raiz, "tablero.html"), r)
        texto = open(os.path.join(self.raiz, "tablero.html"), encoding="utf-8").read()
        self.assertIn("doblar", texto)
        self.assertIn("refresh", texto)
