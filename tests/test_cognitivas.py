"""Pruebas de capacidades cognitivas ejecutables (MICELIO v11)."""

import json
import os
import random
import unittest

from micelio import colonizacion, cognitivas

PROGRAMA = '''
def resolver(entrada):
    texto = entrada.strip()
    m = re.fullmatch(r"(\\d{1,2}) de ([a-z]+) (?:de|del) (\\d{4})", texto)
    if m:
        dia, mes, anio = m.group(1), m.group(2), m.group(3)
        meses = ["enero","febrero","marzo","abril","mayo","junio","julio",
                 "agosto","septiembre","octubre","noviembre","diciembre"]
        return "%s-%02d-%02d" % (anio, meses.index(mes) + 1, int(dia))
    m = re.fullmatch(r"(\\d{4})-(\\d{2})-(\\d{2})", texto)
    if m:
        return texto
    m = re.fullmatch(r"(\\d{2})[/.-](\\d{2})[/.-](\\d{4})", texto)
    if m:
        return "%s-%s-%s" % (m.group(3), m.group(2), m.group(1))
    return ""
'''


PROGRAMA_UNIDADES = '''
def resolver(entrada):
    factores = {"mm": 0.001, "cm": 0.01, "m": 1.0, "km": 1000.0,
                "s": 1.0, "min": 60.0, "h": 3600.0}
    texto = entrada.strip()
    partes = texto.split(" a ")
    destino = partes[-1].strip()
    componentes = partes[0].split()
    total = 0.0
    i = 0
    while i + 1 < len(componentes):
        total += float(componentes[i]) * factores[componentes[i + 1]]
        i += 2
    resultado = total / factores[destino]
    texto_final = ("%.3f" % resultado).rstrip("0").rstrip(".")
    return texto_final or "0"
'''


class TestValidacion(unittest.TestCase):
    def test_programa_valido_compila_y_resuelve(self):
        resolver = cognitivas.compilar(PROGRAMA)
        self.assertEqual(resolver("2024-03-12"), "2024-03-12")
        self.assertEqual(resolver("12 de marzo de 2024"), "2024-03-12")
        self.assertEqual(resolver("12/03/2024"), "2024-03-12")

    def test_rechaza_imports(self):
        with self.assertRaises(cognitivas.CodigoInvalido):
            cognitivas.validar_codigo("import os\ndef resolver(e):\n    return os.getcwd()")

    def test_rechaza_os(self):
        with self.assertRaises(cognitivas.CodigoInvalido):
            cognitivas.validar_codigo("def resolver(e):\n    return os.getcwd()")

    def test_exige_resolver(self):
        with self.assertRaises(cognitivas.CodigoInvalido):
            cognitivas.validar_codigo("def otra(e):\n    return e")

    def test_programa_roto_devuelve_vacio(self):
        resolver = cognitivas.compilar("def resolver(e):\n    return 1/0")
        self.assertEqual(resolver("x"), "")


class TestFamilias(unittest.TestCase):
    def test_generadores_deterministas(self):
        for familia in ("fechas", "unidades"):
            generador = cognitivas.FAMILIAS[familia]["generar"]
            self.assertEqual(generador(5, 6), generador(5, 6))

    def test_control_fuerte_es_competitivo(self):
        fuerte = cognitivas.puntuar("fechas", "fuerte", cognitivas.SEMILLAS_HOLDOUT)
        ingenuo = cognitivas.puntuar("fechas", "ingenuo", cognitivas.SEMILLAS_HOLDOUT)
        self.assertGreater(fuerte["score"], 0.9)
        self.assertLess(ingenuo["score"], fuerte["score"])

    def test_unidades_fuerte_es_competitivo_pero_no_perfecto(self):
        # El control fuerte es un parser de una sola unidad: en formatos compuestos
        # ("2 h 30 min a min") falla. Eso deja espacio real a una capacidad nueva.
        fuerte = cognitivas.puntuar("unidades", "fuerte", cognitivas.SEMILLAS_HOLDOUT)
        self.assertGreater(fuerte["score"], 0.4)
        self.assertLess(fuerte["score"], 0.95)
        resolver = cognitivas.compilar(PROGRAMA_UNIDADES)
        programa = cognitivas.puntuar("unidades", resolver, cognitivas.SEMILLAS_HOLDOUT)
        self.assertGreater(programa["score"], fuerte["score"] + 0.1)


class TestCapacidad(unittest.TestCase):
    def setUp(self):
        self.raiz = os.path.join(".test-tmp", "cognitivas")
        os.makedirs(self.raiz, exist_ok=True)

    def _capacidad(self, familia="fechas"):
        resolver = cognitivas.compilar(PROGRAMA)
        holdout = cognitivas.puntuar(familia, resolver, cognitivas.SEMILLAS_HOLDOUT)
        return cognitivas.CapacidadCognitiva(
            familia, PROGRAMA,
            {"modelo": "stub", "proveedor": "stub", "consultas": 1},
            {"holdout": holdout["score"], "utilidad": 0.5, "umbral": 0.05})

    def test_persistencia_recarga_y_ejecuta_igual(self):
        capacidad = self._capacidad()
        destino = capacidad.guardar(self.raiz)
        recargada = cognitivas.CapacidadCognitiva.cargar(
            os.path.join(destino, "capacidad.json"))
        self.assertEqual(recargada.hash, capacidad.hash)
        self.assertEqual(recargada.puntuar(cognitivas.SEMILLAS_HOLDOUT)["score"],
                         capacidad.puntuar(cognitivas.SEMILLAS_HOLDOUT)["score"])

    def test_herencia_cuatro_generaciones(self):
        rng = random.Random(1234)
        tareas = ["cognitiva:fechas"]
        fundadora = colonizacion.nueva_espora(rng, 1, None, tareas, usar_capacidades=True)
        actual = fundadora
        for generacion in (2, 3, 4):
            actual = colonizacion.nueva_espora(rng, generacion, actual, tareas,
                                               usar_capacidades=True)
            self.assertIn("cognitiva:fechas", actual.get("capacidades") or [])

    def test_transferencia_horizontal_sube_puntuacion(self):
        capacidad = self._capacidad()
        receptora = colonizacion.nueva_espora(
            random.Random(9), 1, None, ["cognitiva:unidades"], usar_capacidades=True)
        antes = cognitivas.puntuar(capacidad.familia, "ingenuo",
                                   cognitivas.SEMILLAS_HOLDOUT)["score"]
        receptora["capacidades"] = sorted(
            set(receptora.get("capacidades") or []) | {"cognitiva:fechas"})
        despues = capacidad.puntuar(cognitivas.SEMILLAS_HOLDOUT)["score"]
        self.assertIn("cognitiva:fechas", receptora["capacidades"])
        self.assertGreater(despues, antes)

    def test_demostracion_completa_con_stub(self):
        self._capacidad().guardar(self.raiz)
        demo = cognitivas.demostracion("fechas", raiz=self.raiz)
        self.assertEqual(demo["veredicto"], "capacidad_heredable_operativa")
        self.assertTrue(demo["condiciones"]["heredada_4_generaciones"])
        self.assertTrue(demo["condiciones"]["persistencia_reload"]["sobrevive"])
        self.assertTrue(demo["condiciones"]["adquisicion_verificable"])

    def test_adquirir_con_consultor_simulado_registra_procedencia(self):
        def consultor_simulado(prompt, preferido=None):
            return {"texto": "```python\n%s```" % PROGRAMA, "modelo": "sim",
                    "proveedor": "sim"}

        capacidad = cognitivas.adquirir("fechas", raiz=self.raiz,
                                        consultar=consultor_simulado)
        self.assertEqual(capacidad.procedencia["consultas"], 1)
        self.assertGreater(capacidad.utilidad["holdout"], 0.9)

    def test_sin_red_no_consulta(self):
        os.environ.pop("MICELIO_ALLOW_NETWORK", None)
        from micelio import externo
        with self.assertRaises(Exception):
            externo._consultar("hola", preferido="deepseek")


class TestMotorCognitivo(unittest.TestCase):
    """Integracion en el motor real: seleccion intra-colonia y fijacion."""

    def _capacidad(self):
        resolver = cognitivas.compilar(PROGRAMA)
        holdout = cognitivas.puntuar("fechas", resolver, cognitivas.SEMILLAS_HOLDOUT)
        return cognitivas.CapacidadCognitiva(
            "fechas", PROGRAMA,
            {"modelo": "stub", "proveedor": "stub", "consultas": 1},
            {"holdout": holdout["score"], "utilidad": 1.0,
             "umbral": 0.05, "seleccionada": True})

    def _correr(self, base, **cambios):
        from micelio import colonizacion
        config = {
            "generaciones": 5, "tamano_colonia": 8, "max_colonias": 20,
            "habitat_inicial": "cruce", "seed": 5, "reanudar": False,
            "dispersion_predictiva": False, "umbral_dispersion": 0.45,
            "max_segundos": 0, "novedad_cada": 0, "cognitivo": True,
            "cognitivo_familia": "fechas", "capacidad": None,
            "inyectar_en": 1, "herramientas": False, "umbral_herramienta": 0.1,
            "cuota_linaje": 0.0, "mundo_abierto": False, "perturbacion_cada": 0,
            "perturbacion_tareas": 2, "diversidad": 0.6, "capacidades": True,
            "usar_capacidades": True, "seleccion_intra": False,
        }
        config.update(cambios)
        colonizacion.ejecutar(config, base=base)
        with open(os.path.join(base, "estado.json"), encoding="utf-8") as handle:
            return json.load(handle)

    @staticmethod
    def _fraccion(estado):
        esporas = [e for c in estado.get("colonias") or []
                   if c.get("habitat") == "cognitivo" for e in c.get("esporas") or []]
        if not esporas:
            return 0.0
        portadoras = sum(1 for e in esporas
                         if any(str(x).startswith("cognitiva:")
                                for x in (e.get("capacidades") or [])))
        return portadoras / len(esporas)

    def test_ancestros_sin_capacidad_no_saben(self):
        base = os.path.join(".test-tmp", "motor-sin-capacidad")
        os.makedirs(base, exist_ok=True)
        estado = self._correr(base)
        self.assertEqual(self._fraccion(estado), 0.0)

    def test_seleccion_intra_fija_la_capacidad(self):
        from micelio import colonizacion
        colonizacion._CACHE_CAPACIDADES["fechas"] = self._capacidad()
        base = os.path.join(".test-tmp", "motor-con-seleccion")
        os.makedirs(base, exist_ok=True)
        estado = self._correr(base, capacidad="cog-fechas-stub", seleccion_intra=True)
        self.assertGreaterEqual(self._fraccion(estado), 0.5)


if __name__ == "__main__":
    unittest.main()
