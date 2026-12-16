"""Pruebas de colonización de espacios nuevos (MICELIO v6)."""

import json
import os
import unittest

from micelio import banco, colonizacion

try:
    from .helpers import fresh_dir
except ImportError:  # discover -s tests
    from helpers import fresh_dir


class TestEspacios(unittest.TestCase):
    def test_los_habitats_cubren_todo_el_banco(self):
        cubiertos = set()
        for tareas in colonizacion.HABITATS.values():
            cubiertos.update(tareas)
        self.assertEqual(cubiertos, set(banco.ids()))

    def test_adyacencia_simetrica_y_valida(self):
        for origen, vecinos in colonizacion.ADYACENCIA.items():
            self.assertIn(origen, colonizacion.HABITATS)
            for vecino in vecinos:
                self.assertIn(vecino, colonizacion.HABITATS)
                self.assertIn(origen, colonizacion.ADYACENCIA[vecino])


class TestColonias(unittest.TestCase):
    def _config(self, generaciones=12):
        return {"generaciones": generaciones, "tamano_colonia": 8, "max_colonias": 6,
                "habitat_inicial": "cuenca", "seed": 2026, "reanudar": False}

    def test_fundacion_y_paso(self):
        import random
        rng = random.Random(1)
        colonia = colonizacion.colonia_fundadora(rng, "cuenca", 6)
        self.assertEqual(len(colonia["esporas"]), 6)
        estado = {"generacion": 0, "colonias": [colonia], "historia": [],
                  "espacios": {n: {"tareas": list(t)} for n, t in colonizacion.HABITATS.items()},
                  "adyacencia": {n: list(v) for n, v in colonizacion.ADYACENCIA.items()}}
        resultado = colonizacion.paso(estado, rng, self._config())
        self.assertEqual(resultado["generacion"], 1)
        self.assertIn("habitats", resultado)
        self.assertTrue(estado["historia"])

    def test_coloniza_espacios_nuevos(self):
        base = fresh_dir("colon-")
        resumen = colonizacion.ejecutar(self._config(16), base=base)
        self.assertGreaterEqual(len(resumen["habitats_ocupados"]), 2)
        self.assertGreaterEqual(resumen["colonias_vivas"], 2)
        self.assertGreaterEqual(resumen["colonias_fundadas"], 1)

    def test_persistencia_y_reanudacion(self):
        base = fresh_dir("colon-re-")
        primera = colonizacion.ejecutar(self._config(4), base=base)
        self.assertEqual(primera["generaciones"], 4)
        ruta = os.path.join(base, "estado.json")
        with open(ruta, encoding="utf-8") as handle:
            estado = json.load(handle)
        self.assertEqual(estado["generacion"], 4)

        config = self._config(9)
        config["reanudar"] = True
        segunda = colonizacion.ejecutar(config, base=base)
        self.assertEqual(segunda["generaciones"], 9)

    def test_cooperacion_ecologica_conecta_colonias_y_habitat_persistente(self):
        import random
        base = fresh_dir("colon-cooperacion-")
        rng = random.Random(77)
        cuenca = colonizacion.colonia_fundadora(rng, "cuenca", 2)
        cruce = colonizacion.colonia_fundadora(rng, "cruce", 2)
        capacidad = "clasificacion"
        for espora in cuenca["esporas"]:
            espora["capacidades"] = ["ordenamiento"]
        for espora in cruce["esporas"]:
            espora["capacidades"] = [capacidad]
        estado = {
            "generacion": 0,
            "colonias": [cuenca, cruce],
            "historia": [],
            "espacios": {n: {"tareas": list(t)} for n, t in colonizacion.HABITATS.items()},
            "adyacencia": {n: list(v) for n, v in colonizacion.ADYACENCIA.items()},
            "mundo": colonizacion.mundo.inicial(),
        }
        config = self._config(2)
        config["tamano_colonia"] = 2
        config.update({"capacidades": True, "cooperacion_ecologica": True,
                       "umbral_cooperacion": 0.0, "max_colonias": 6,
                       "_base_run": base})
        resultado = colonizacion.paso(estado, rng, config)
        ruta = os.path.join(base, "habitat", "tablero.json")
        self.assertTrue(os.path.exists(ruta))
        with open(ruta, encoding="utf-8") as handle:
            tablero = json.load(handle)
        tipos = {p["tipo"] for p in tablero["publicaciones"]}
        self.assertIn("necesidad_ecologica", tipos)
        self.assertIn("oferta_ecologica", tipos)
        self.assertTrue(any(t.startswith("transferencia_ecologica_") for t in tipos))
        self.assertTrue(estado.get("mapa_colonias_habitat"))
        self.assertTrue(os.path.exists(os.path.join(base, "habitat", "eventos.jsonl")))
        self.assertGreaterEqual(resultado["generacion"], 1)

    def test_mapa_de_colonias_se_conserva_en_checkpoint_compacto(self):
        estado = {"generacion": 1, "colonias": [], "historia": [],
                  "mapa_colonias_habitat": {"c_1": "col-1"}}
        compacto = colonizacion._compactar(estado)
        self.assertEqual(compacto["mapa_colonias_habitat"], {"c_1": "col-1"})

    def test_herramienta_adquirida_se_descubre_transfiere_y_se_hereda(self):
        import random
        import shutil
        from micelio.habitat.manifiesto import Herramienta

        base = fresh_dir("colon-herramienta-ejecutable-")
        herramienta = Herramienta(
            "clasificador-adquirido", "clasificador de texto adquirido",
            "clasificacion",
            "def main(entrada):\n"
            "    texto = (entrada.get('texto') or '').lower()\n"
            "    return {'categoria': 'factura' if 'factura' in texto else 'otro'}\n",
            {"entrada": {"texto": "texto"}, "salida": {"categoria": "etiqueta"}},
            {"origen": "especialista-externo", "consultas_externas": 1},
            etiquetas=["clasificacion", "texto"],
            pruebas=[
                {"nombre": "dev-factura", "entrada": {"texto": "Factura A-1"},
                 "salida": {"categoria": "factura"}},
                {"nombre": "dev-otro", "entrada": {"texto": "mensaje libre"},
                 "salida": {"categoria": "otro"}},
            ],
            casos_holdout=[
                {"nombre": "holdout-factura", "entrada": {"texto": "Factura B-9"},
                 "salida": {"categoria": "factura"}},
                {"nombre": "holdout-otro", "entrada": {"texto": "aviso general"},
                 "salida": {"categoria": "otro"}},
            ],
            casos_uso=[
                {"nombre": "mision-factura", "mision": "clasificar_documento",
                 "etiquetas": ["clasificacion"],
                 "entrada": {"texto": "Factura C-2"},
                 "salida": {"categoria": "factura"}},
                {"nombre": "mision-aviso", "mision": "clasificar_documento",
                 "etiquetas": ["clasificacion"],
                 "entrada": {"texto": "aviso interno"},
                 "salida": {"categoria": "otro"}},
            ])
        ruta = herramienta.guardar(base)

        rng = random.Random(91)
        donante = colonizacion.colonia_fundadora(rng, "cuenca", 3)
        receptora = colonizacion.colonia_fundadora(rng, "ladera", 3)
        estado = {
            "generacion": 0,
            "colonias": [donante, receptora],
            "historia": [],
            "espacios": {n: {"tareas": list(t)} for n, t in colonizacion.HABITATS.items()},
            "adyacencia": {n: list(v) for n, v in colonizacion.ADYACENCIA.items()},
            "mundo": colonizacion.mundo.inicial(),
        }
        config = self._config(2)
        config.update({
            "tamano_colonia": 3, "capacidades": True,
            "cooperacion_ecologica": True,
            "herramientas_adquiridas": [ruta],
            "umbral_cooperacion": 0.0, "_base_run": os.path.join(base, "run"),
        })

        resultado = colonizacion.paso(estado, rng, config)
        registro = estado["herramientas_ejecutables"][herramienta.id]
        self.assertEqual(registro["colonia_oferente"], donante["id"])
        self.assertEqual(len(registro["receptores"]), 1)
        self.assertNotEqual(registro["receptores"][0], donante["id"])
        receptora_real = next(
            c for c in estado["colonias"] if c["id"] == registro["receptores"][0])
        self.assertEqual(resultado["transferencias_ejecutables"], 1)
        self.assertEqual(resultado["misiones_herramientas_ejecutadas"], 2)
        utilidad = registro["utilidad"]["clasificar_documento"]
        self.assertEqual(utilidad["ejecuciones"], 2)
        self.assertEqual(utilidad["aciertos"], 2)
        self.assertEqual(utilidad["score"], 1.0)
        self.assertEqual(len(registro["misiones"]), 2)
        self.assertTrue(all(x["ok"] for x in registro["misiones"]))

        campeon = max(receptora_real["esporas"],
                      key=lambda e: float(e.get("aptitud_holdout") or 0.0))
        self.assertIn(herramienta.id, campeon["herramientas"])
        descendiente = colonizacion.nueva_espora(
            rng, generacion=2, padre=campeon, tareas=colonizacion.HABITATS["ladera"],
            usar_capacidades=True, permitir_adquisicion=False)
        self.assertIn(herramienta.id, descendiente["herramientas"])

        raiz_habitat = os.path.join(config["_base_run"], "habitat")
        with open(os.path.join(raiz_habitat, "tablero.json"), encoding="utf-8") as handle:
            tablero = json.load(handle)
        tipos = {p["tipo"] for p in tablero["publicaciones"]}
        self.assertIn("necesidad_capacidad", tipos)
        self.assertIn("oferta_capacidad", tipos)
        self.assertIn("necesidad_resuelta", tipos)
        self.assertIn("feedback_capacidad", tipos)
        self.assertIn("mision_herramienta_ejecutada", tipos)
        compacto = colonizacion._compactar(estado)
        self.assertIn(herramienta.id, compacto["herramientas_ejecutables"])
        self.assertEqual(
            compacto["herramientas_ejecutables"][herramienta.id]["utilidad"]
            ["clasificar_documento"]["score"], 1.0)
        colonia_compacta = next(
            x for x in compacto["colonias"] if x["id"] == receptora_real["id"])
        self.assertTrue(any(
            herramienta.id in (espora.get("herramientas") or [])
            for espora in colonia_compacta["esporas"]))

    def test_colonia_compone_herramientas_y_transfiere_la_nueva(self):
        import random
        from micelio.habitat.manifiesto import Herramienta
        from micelio.habitat.programador import programar_aplicador_impuesto

        base = fresh_dir("colon-composicion-herramientas-")
        conversor = Herramienta(
            "conversor-moneda-componible", "conversor de moneda",
            "moneda",
            "def main(entrada):\\n"
            "    texto = entrada.get('texto', '')\\n"
            "    partes = texto.split()\\n"
            "    importe = float(partes[1]) * float(partes[6].replace(',', '.'))\\n"
            "    return {'importe': round(importe, 2)}\\n",
            {"entrada": {"tipo": "dict", "campos": ["texto"]},
             "salida": {"tipo": "dict", "campos": ["importe"]}},
            {"origen": "especialista-externo", "consultas_externas": 1},
            etiquetas=["moneda", "adquirida", "conversion"],
            pruebas=[
                {"nombre": "dev-1", "entrada": {"texto": "convertir 8 USD a EUR tasa 0.95"},
                 "salida": {"importe": 7.6}},
                {"nombre": "dev-2", "entrada": {"texto": "convertir 200 EUR a USD tasa 1.05"},
                 "salida": {"importe": 210.0}},
            ],
            casos_holdout=[
                {"nombre": "holdout-1", "entrada": {"texto": "convertir 3 GBP a EUR tasa 1.25"},
                 "salida": {"importe": 3.75}},
                {"nombre": "holdout-2", "entrada": {"texto": "convertir 17 CAD a USD tasa 0.74"},
                 "salida": {"importe": 12.58}},
            ],
            casos_uso=[
                {"nombre": "uso-1", "mision": "conversion_moneda",
                 "etiquetas": ["moneda", "conversion"],
                 "entrada": {"texto": "convertir 23 USD a JPY tasa 149.25"},
                 "salida": {"importe": 3432.75}},
                {"nombre": "uso-2", "mision": "conversion_moneda",
                 "etiquetas": ["moneda", "conversion"],
                 "entrada": {"texto": "convertir 18 EUR a CHF tasa 0.96"},
                 "salida": {"importe": 17.28}},
            ])
        impuesto = programar_aplicador_impuesto("colonia-fabrica")
        ruta_conversor = conversor.guardar(base)
        ruta_impuesto = impuesto.guardar(base)

        rng = random.Random(313)
        donante = colonizacion.colonia_fundadora(rng, "cuenca", 3)
        receptora = colonizacion.colonia_fundadora(rng, "ladera", 3)
        estado = {
            "generacion": 0, "colonias": [donante, receptora], "historia": [],
            "espacios": {n: {"tareas": list(v)} for n, v in colonizacion.HABITATS.items()},
            "adyacencia": {n: list(v) for n, v in colonizacion.ADYACENCIA.items()},
            "mundo": colonizacion.mundo.inicial(),
        }
        config = self._config(2)
        config.update({
            "tamano_colonia": 3, "capacidades": True,
            "cooperacion_ecologica": True, "umbral_cooperacion": 0.0,
            "herramientas_adquiridas": [ruta_conversor, ruta_impuesto],
            "_base_run": os.path.join(base, "run"),
        })

        resultado = colonizacion.paso(estado, rng, config)
        compuestas = [
            (identificador, ficha) for identificador, ficha
            in estado["herramientas_ejecutables"].items()
            if ficha.get("dependencias")
        ]
        self.assertEqual(len(compuestas), 1, "diagnóstico de composición: %r" % resultado.get("herramientas"))
        identificador, ficha = compuestas[0]
        self.assertEqual(set(ficha["dependencias"]), {conversor.id, impuesto.id})
        self.assertEqual(resultado["herramientas_compuestas"], 1)
        self.assertGreaterEqual(resultado["misiones_compuestas_ejecutadas"], 2)
        self.assertTrue(ficha["misiones"])
        self.assertTrue(all(m["ok"] for m in ficha["misiones"]))
        self.assertEqual(
            {m["mision"] for m in ficha["misiones"]},
            {"conversion_moneda_compuesta_moneda"})
        self.assertEqual(
            ficha["utilidad"]["conversion_moneda_compuesta_moneda"]["score"], 1.0)

        receptora_real = next(
            c for c in estado["colonias"] if c["id"] in ficha["receptores"])
        campeon = max(receptora_real["esporas"],
                      key=lambda e: float(e.get("aptitud_holdout") or 0.0))
        self.assertIn(identificador, campeon["herramientas"])
        descendiente = colonizacion.nueva_espora(
            rng, generacion=2, padre=campeon,
            tareas=colonizacion.HABITATS[receptora_real["habitat"]],
            usar_capacidades=True, permitir_adquisicion=False)
        self.assertIn(identificador, descendiente["herramientas"])

    def test_la_serie_muestra_crecimiento(self):
        base = fresh_dir("colon-serie-")
        resumen = colonizacion.ejecutar(self._config(16), base=base)
        habitats = [punto["habitats"] for punto in resumen["serie"]]
        self.assertGreaterEqual(max(habitats), 3)
        self.assertLessEqual(habitats[0], 2)  # arranca con una colonia (y puede fundar en la 1)
        self.assertGreaterEqual(habitats[-1], max(habitats) - 1)  # no colapsa


if __name__ == "__main__":
    unittest.main()
