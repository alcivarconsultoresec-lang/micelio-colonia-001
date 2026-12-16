"""Pruebas del ecosistema/hábitat (MICELIO arquitectura C)."""

import json
import os
import unittest

from micelio.habitat import Habitat, Herramienta, Planificador
from micelio.habitat import programador, sandbox

BASE = os.path.join(".test-tmp", "habitat")


def _limpiar(nombre):
    import shutil
    ruta = os.path.join(BASE, nombre)
    shutil.rmtree(ruta, ignore_errors=True)
    return ruta


class TestSandbox(unittest.TestCase):
    def test_bloquea_red_subproceso_escritura_y_os(self):
        salida = sandbox.verificar_aislamiento(os.path.join(BASE, "sandbox"))
        self.assertTrue(salida["aislado"], salida)
        for clave in ("red", "subproceso", "escritura", "import_os"):
            self.assertFalse(salida[clave]["ok"], clave)

    def test_ejecuta_codigo_permitido(self):
        resultado = sandbox.ejecutar(
            "def main(e):\n    return {'doble': e['x'] * 2}",
            {"x": 21}, raiz=os.path.join(BASE, "sandbox"))
        self.assertTrue(resultado.ok)
        self.assertEqual(resultado.salida, {"doble": 42})

    def test_corta_por_tiempo(self):
        resultado = sandbox.ejecutar(
            "def main(e):\n    while True:\n        pass",
            {}, timeout=0.5, raiz=os.path.join(BASE, "sandbox"))
        self.assertFalse(resultado.ok)
        self.assertIn("tiempo", resultado.error or "")


class TestHerramientas(unittest.TestCase):
    def test_extractor_se_verifica(self):
        herramienta = programador.programar_extractor("col-a")
        self.assertTrue(herramienta.verificar()["ok"])
        ejecucion = herramienta.ejecutar({"texto": "pedido: X-1 unidades: 2 precio: 9,5"})
        self.assertTrue(ejecucion.ok)
        self.assertEqual(ejecucion.salida["campos"]["pedido"], "X-1")

    def test_clasificador_se_verifica(self):
        herramienta = programador.programar_clasificador("col-b")
        self.assertTrue(herramienta.verificar()["ok"])

    def test_manifiesto_tiene_contrato_hash_y_procedencia(self):
        herramienta = programador.programar_extractor("col-a")
        datos = herramienta.a_json()
        for clave in ("id", "contrato", "hash", "procedencia", "pruebas", "permisos",
                      "limites", "historial", "descendencia", "dependencias"):
            self.assertIn(clave, datos)
        self.assertEqual(len(herramienta.hash), 64)

    def test_persistencia_de_artefacto(self):
        herramienta = programador.programar_clasificador("col-b")
        ruta = herramienta.guardar(_limpiar("herramientas"))
        recargada = Herramienta.cargar(ruta)
        self.assertEqual(recargada.hash, herramienta.hash)
        self.assertTrue(recargada.verificar()["ok"])

    def test_holdout_independiente_persiste_y_esta_protegido_por_hash(self):
        herramienta = Herramienta(
            "herr-holdout", "herramienta con holdout", "prueba",
            "def main(entrada):\n    return {'y': entrada['x'] + 1}\n",
            {"entrada": "x", "salida": "y"}, {"origen": "test"},
            pruebas=[{"entrada": {"x": 1}, "salida": {"y": 2}}],
            casos_holdout=[
                {"entrada": {"x": 4}, "salida": {"y": 5}},
                {"entrada": {"x": 8}, "salida": {"y": 9}},
            ],
            casos_uso=[
                {"mision": "suma", "etiquetas": ["aritmetica"],
                 "entrada": {"x": 10}, "salida": {"y": 11}},
            ])
        ruta = herramienta.guardar(_limpiar("holdout"))
        recargada = Herramienta.cargar(ruta)
        self.assertEqual(recargada.casos_holdout, herramienta.casos_holdout)
        self.assertEqual(recargada.casos_uso, herramienta.casos_uso)
        self.assertEqual(recargada.hash, herramienta.hash)
        recargada.casos_uso[0]["salida"]["y"] = -2
        self.assertNotEqual(recargada._hash(), recargada.hash)
        recargada.casos_uso = herramienta.casos_uso
        recargada.casos_holdout[0]["salida"]["y"] = -1
        self.assertNotEqual(recargada._hash(), recargada.hash)


class TestComposicion(unittest.TestCase):
    def test_compuesta_depende_de_ambas(self):
        extraer = programador.programar_extractor("col-a")
        clasificar = programador.programar_clasificador("col-b")
        compuesta = programador.componer("col-c", extraer, clasificar)
        self.assertEqual(set(compuesta.dependencias), {extraer.id, clasificar.id})
        self.assertTrue(compuesta.verificar()["ok"], compuesta.verificar())
        ejecucion = compuesta.ejecutar({"texto": "Factura pedido: C-3 unidades: 5"})
        self.assertTrue(ejecucion.ok)
        self.assertEqual(ejecucion.salida["campos"]["pedido"], "C-3")
        self.assertEqual(ejecucion.salida["categoria"], "factura")


class TestHabitat(unittest.TestCase):
    def setUp(self):
        self.base = _limpiar("nucleo")
        self.habitat = Habitat(self.base, "habitat-test")
        self.plan = Planificador(self.habitat)

    def test_identidad_y_recursos(self):
        estado = self.habitat.estado()
        self.assertTrue(estado["habitat"]["id"].startswith("hab-"))
        self.assertGreaterEqual(estado["recursos"]["cpu"], 1)

    def test_colonias_especializadas(self):
        a = self.habitat.crear_colonia("a", ["extraccion"])
        b = self.habitat.crear_colonia("b", ["clasificacion"])
        self.assertNotEqual(a["id"], b["id"])
        self.assertEqual(len(self.habitat.colonias()), 2)

    def test_transferencia_ejecuta_en_destino(self):
        a = self.habitat.crear_colonia("a", ["extraccion"])
        b = self.habitat.crear_colonia("b", ["uso"])
        herramienta = programador.programar_extractor(a["id"])
        self.habitat.registrar_herramienta(herramienta, a["id"])
        resultado = self.habitat.transferir(a["id"], b["id"], herramienta.id)
        self.assertTrue(resultado["ok"])
        self.assertTrue(resultado["ejecutada_en_destino"])
        ids = [c["id"] for c in self.habitat.capacidades_de(b["id"])]
        self.assertIn(herramienta.id, ids)

    def test_descubrimiento_en_tablero(self):
        a = self.habitat.crear_colonia("a", ["extraccion"])
        herramienta = programador.programar_extractor(a["id"])
        self.habitat.registrar_herramienta(herramienta, a["id"])
        self.habitat.tablero.publicar("oferta", {"herramienta": herramienta.id})
        encontrados = self.habitat.tablero.buscar(herramienta.id)
        self.assertTrue(encontrados)

    def test_interrupcion_y_reanudacion(self):
        a = self.habitat.crear_colonia("a", ["extraccion"])
        self.plan.encolar("programar_extraccion", a["id"])
        self.plan.encolar("programar_clasificacion", a["id"])
        self.plan.procesar(limite=1)
        pendientes = len(self.plan.pendientes())
        self.assertEqual(pendientes, 1)
        # proceso nuevo sobre el mismo disco
        otro = Habitat(self.base, "habitat-test")
        plan2 = Planificador(otro)
        self.assertEqual(len(plan2.pendientes()), 1)
        plan2.procesar()
        self.assertEqual(len(plan2.pendientes()), 0)
        self.assertEqual(len(otro.estado()["herramientas"]), 2)

    def test_observatorio_con_datos_reales(self):
        from micelio.habitat import observatorio
        a = self.habitat.crear_colonia("a", ["extraccion"])
        herramienta = programador.programar_extractor(a["id"])
        self.habitat.registrar_herramienta(herramienta, a["id"])
        destino = os.path.join(self.base, "obs.html")
        observatorio.generar(self.habitat.estado(), destino,
                             sandbox.verificar_aislamiento(os.path.join(self.base, "sb")))
        with open(destino, encoding="utf-8") as handle:
            html = handle.read()
        self.assertIn("MICELIO · Hábitat", html)
        self.assertIn(herramienta.id[:18], html)


class TestPruebaDeFuego(unittest.TestCase):
    def test_experimento_completo(self):
        from micelio.habitat import experimento
        registro = experimento.ejecutar(os.path.join(BASE, "fuego"))
        self.assertIn(registro["veredicto"], ("habitat_funcional", "habitat_parcial"))
        self.assertGreaterEqual(registro["cumplidas"], 13, registro["condiciones"])
        self.assertTrue(registro["condiciones"]["1_runtime_operativo"])
        self.assertTrue(registro["condiciones"]["2_sandbox_aislado"])
        self.assertTrue(registro["condiciones"]["10_nueva_herramienta_cooperativa"])
        self.assertTrue(registro["condiciones"]["11_herencia_y_uso"])
        self.assertTrue(registro["condiciones"]["12_recuperacion_tras_interrupcion"])
        self.assertTrue(os.path.exists(os.path.join(BASE, "fuego", "resultado.json")))


class TestComposicionEmergente(unittest.TestCase):
    def setUp(self):
        from micelio.habitat import programador
        self.p = programador
        self.ext = programador.programar_extractor("col-a")
        self.cla = programador.programar_clasificador("col-b")
        self.for_ = programador.programar_formateador("col-c")

    def test_compatibilidad_por_contrato(self):
        self.assertTrue(self.p.compatibilidad(self.ext, self.for_)["compatible"])
        rechazo = self.p.compatibilidad(self.cla, self.for_)
        self.assertFalse(rechazo["compatible"])
        self.assertIn("campos", rechazo["faltan"])

    def test_descubre_solo_pares_con_datos(self):
        pares = self.p.descubrir_pares([self.ext, self.cla, self.for_])
        self.assertEqual(len(pares), 1)
        self.assertEqual(pares[0]["campos_compartidos"], ["campos"])

    def test_sintesis_rechaza_incompatible(self):
        with self.assertRaises(ValueError):
            self.p.sintetizar_pipeline("col-c", self.cla, self.for_)

    def test_pipeline_generico_ejecuta(self):
        pipe = self.p.sintetizar_pipeline("col-c", self.ext, self.for_)
        self.assertEqual(set(pipe.dependencias), {self.ext.id, self.for_.id})
        verificacion = self.p.verificar_pipeline(pipe, self.ext, self.for_)
        self.assertTrue(verificacion["ok"], verificacion)
        salida = pipe.ejecutar({"texto": "pedido: T-1 unidades: 2"}).salida
        self.assertIn("T-1", salida["paso_b"]["ficha"])

    def test_experimento_emergente_completo(self):
        from micelio.habitat import emergente
        registro = emergente.ejecutar(os.path.join(BASE, "emergente"))
        self.assertGreaterEqual(registro["cumplidas"], 11,
                                registro["condiciones"])
        self.assertIn(registro["veredicto"], ("composicion_emergente_funcional",
                                              "composicion_emergente_parcial"))
        self.assertEqual(len(registro["pares_descubiertos"]), 1)


class TestSeleccionPorUtilidad(unittest.TestCase):
    def setUp(self):
        from micelio.habitat import programador
        self.p = programador
        self.herramientas = [
            programador.programar_extractor("a"),
            programador.programar_clasificador("b"),
            programador.programar_formateador("c"),
            programador.programar_archivador("d"),
            programador.programar_etiquetador("e"),
        ]

    def test_descubre_varios_caminos(self):
        caminos = self.p.descubrir_caminos(self.herramientas)
        self.assertGreaterEqual(len(caminos), 4)
        self.assertTrue(all(len(c) >= 2 for c in caminos))

    def test_cadena_tres_pasos(self):
        ext, _, for_, arch, _ = self.herramientas
        cadena = self.p.sintetizar_cadena("f", [ext, for_, arch])
        self.assertEqual(cadena.dependencias, [ext.id, for_.id, arch.id])
        salida = cadena.ejecutar({"texto": "pedido: S-1 unidades: 2"}).salida
        self.assertIn("S-1", json.dumps(salida))

    def test_puntuar_salida(self):
        self.assertEqual(self.p.puntuar_salida({"a": "X-1", "b": 2},
                                               {"a": "X-1", "b": "2"}), 1.0)
        self.assertEqual(self.p.puntuar_salida({"a": "otro"}, {"a": "X-1"}), 0.0)

    def test_seleccion_elige_ganador_y_registra_razones(self):
        from micelio.habitat import seleccion
        registro = seleccion.ejecutar(os.path.join(BASE, "seleccion"))
        self.assertGreaterEqual(registro["cumplidas"], 11, registro["condiciones"])
        self.assertEqual(registro["veredicto"], "seleccion_por_utilidad_funcional")
        self.assertGreaterEqual(len(registro["candidatos"]), 4)
        self.assertTrue(all(d["razon"] for d in registro["descartados"]))
        ganador = registro["ganador"]
        self.assertEqual(ganador["tipos"][:2], ["extraccion", "formateo"])
        self.assertEqual(len(registro["descartados"]),
                         len(registro["candidatos"]) - 1)


class TestEvolucionAcumulativa(unittest.TestCase):
    def setUp(self):
        from micelio.habitat import evolucion
        self.evo = evolucion

    def test_variantes_deterministas(self):
        a = [h.id for h in self.evo.variantes("col")]
        b = [h.id for h in self.evo.variantes("col")]
        self.assertEqual(a, b)
        self.assertEqual(len(a), 3)

    def test_la_mejor_variante_extrae_mas_campos(self):
        v0, v1, v2 = self.evo.variantes("col")
        p0 = self.evo.puntuar(v0, self.evo.RESERVADO)["score"]
        p2 = self.evo.puntuar(v2, self.evo.RESERVADO)["score"]
        self.assertGreater(p2, p0)
        self.assertGreaterEqual(p2, 0.9)

    def test_experimento_evolucion(self):
        registro = self.evo.ejecutar(os.path.join(BASE, "evolucion"))
        self.assertGreaterEqual(registro["cumplidas"], 11, registro["condiciones"])
        self.assertEqual(registro["veredicto"], "evolucion_acumulativa_funcional")
        self.assertGreater(registro["ganadora"]["reservado"],
                           registro["control"]["reservado"])
        self.assertTrue(registro["condiciones"]["8_transmitida_y_ejecutada"])
        self.assertTrue(registro["condiciones"]["9_combinable"])


class TestMutacionControlada(unittest.TestCase):
    def setUp(self):
        from micelio.habitat import mutacion
        self.m = mutacion

    def test_mutar_usa_operadores_variados(self):
        import random
        rng = random.Random(5)
        codigo = self.m.BASE
        operadores = set()
        for _ in range(40):
            mutacion = self.m.mutar(codigo, rng)
            if mutacion:
                operadores.add(mutacion["operador"])
                codigo = mutacion["codigo"]
        self.assertTrue({"insertar", "eliminar"} <= operadores, operadores)

    def test_eliminar_quita_el_gen(self):
        codigo = self.m.insertar(self.m.BASE, "precio_punto")
        self.assertIn("precio_punto", self.m.genes_presentes(codigo))
        sin = self.m.eliminar(codigo, "precio_punto")
        self.assertNotIn("precio_punto", self.m.genes_presentes(sin))
        self.m.validar(sin)

    def test_romper_debilita_el_lector(self):
        codigo = self.m.romper(self.m.BASE, "unidades")
        self.assertNotIn("unidades", codigo)
        self.m.validar(codigo)

    def test_recombinar_une_genes(self):
        import random
        a = self.m.mutar(self.m.BASE, random.Random(2))["codigo"]
        b = self.m.mutar(self.m.BASE, random.Random(3))["codigo"]
        cruce = self.m.recombinar(a, b)
        self.assertTrue(self.m.genes_presentes(a) <= self.m.genes_presentes(cruce))
        self.assertTrue(self.m.genes_presentes(b) <= self.m.genes_presentes(cruce))
        self.m.validar(cruce)

    def test_experimento_mutacion_controlada(self):
        registro = self.m.ejecutar(os.path.join(BASE, "mutacion"))
        self.assertGreaterEqual(registro["cumplidas"], 11, registro["condiciones"])
        self.assertEqual(registro["veredicto"], "mutacion_controlada_funcional")
        comparacion = registro["comparacion"]
        self.assertGreater(comparacion["seleccion_media"],
                           comparacion["control_media"])
        self.assertGreaterEqual(comparacion["victorias_seleccion"], 2)
        self.assertIn(registro["condiciones"]["2_mutaciones_no_solo_aditivas"], (True,))

class TestParametrosYReparacion(unittest.TestCase):
    def setUp(self):
        from micelio.habitat import evolucion_familias as ef
        self.ef = ef

    def test_parametrizar_cambia_y_valida(self):
        import random
        base = self.ef.FAMILIAS["pedidos"]["base"]
        cambios = []
        for semilla in range(30):
            nuevo = self.ef.parametrizar(base, random.Random(semilla))
            if nuevo:
                cambios.append(nuevo)
                self.assertNotEqual(nuevo, base)
                self.ef.ast.parse(nuevo)
        self.assertTrue(cambios, "ninguna parametrizacion valida")

    def test_reparar_restaura_bloque(self):
        base = self.ef.FAMILIAS["pedidos"]["base"]
        roto = self.ef.romper(base, "pedidos")["codigo"]
        self.assertNotIn("pedido", roto)
        reparado = self.ef.reparar(roto, "pedidos")["codigo"]
        self.assertIn("pedido", reparado)

    def test_experimento_dos_familias(self):
        registro = self.ef.ejecutar(os.path.join(BASE, "familias"))
        self.assertGreaterEqual(registro["cumplidas"], 10, registro["condiciones"])
        self.assertEqual(registro["veredicto"],
                         "parametros_y_reparacion_funcional")
        resumen = registro["resumen"]
        for familia in ("pedidos", "contactos"):
            self.assertGreater(resumen[familia]["seleccion_media"],
                               resumen[familia]["aleatorio_media"])
            self.assertGreaterEqual(resumen[familia]["seleccion_media"],
                                    resumen[familia]["reparacion_media"])
        self.assertIn("parametrizar", registro["operadores_vistos"])


class TestAdaptacion(unittest.TestCase):
    def setUp(self):
        from micelio.habitat import adaptacion
        self.ad = adaptacion

    def test_mutar_genera_codigo_valido(self):
        import random
        codigo = self.ad.BASE_A
        rng = random.Random(3)
        cambios = 0
        for _ in range(20):
            mutacion = self.ad.mutar(codigo, rng)
            if mutacion:
                cambios += 1
                self.ad.ast.parse(mutacion["codigo"])
                codigo = mutacion["codigo"]
        self.assertGreater(cambios, 5)

    def test_experimento_adaptacion(self):
        registro = self.ad.ejecutar(os.path.join(BASE, "adaptacion"))
        self.assertGreaterEqual(registro["cumplidas"], 10, registro["condiciones"])
        self.assertEqual(registro["veredicto"], "adaptacion_funcional")
        metricas = registro["metricas"]
        self.assertGreater(metricas["despues_mundo_b"], metricas["antes_mundo_b"])
        self.assertGreater(metricas["despues_mundo_b"],
                           metricas["control_aleatorio_b"])
        self.assertGreaterEqual(metricas["retencion_mundo_a"], 0.9)


class TestAcumulacion(unittest.TestCase):
    def setUp(self):
        from micelio.habitat import acumulacion
        import shutil
        self.ac = acumulacion
        self.raiz = os.path.join(BASE, "acum")
        shutil.rmtree(self.raiz, ignore_errors=True)
        os.makedirs(self.raiz, exist_ok=True)
        self.registro = os.path.join(self.raiz, "registro.json")

    def test_convergencia_multifamilia_y_novedad(self):
        registro, resumen = self.ac.ejecutar(self.registro, self.raiz)
        self.assertEqual(set(resumen), {"pedidos", "contactos"})
        self.ac.guardar(registro, self.registro)
        for familia, datos in resumen.items():
            self.assertGreaterEqual(datos["aceptadas"], 1, familia)
            self.assertTrue(datos["ciclos"], familia)
            if datos["rechazadas"] >= self.ac.MAX_RECHAZOS:
                self.assertTrue(datos["convergida"], familia)
        aceptadas = [c for c in registro["capacidades"] if c.get("padre")]
        self.assertTrue(aceptadas)
        for capacidad in aceptadas:
            self.assertIn("novedad", capacidad)
            self.assertIn("estructural", capacidad["novedad"])
            self.assertIn("jaccard", capacidad["novedad"])

    def test_registro_releible_y_versionado(self):
        registro, _ = self.ac.ejecutar(self.registro, self.raiz)
        self.ac.guardar(registro, self.registro)
        releido = self.ac.cargar(self.registro)
        por_familia = {}
        for capacidad in releido["capacidades"]:
            por_familia.setdefault(capacidad["familia"], []).append(capacidad["version"])
        self.assertIn("pedidos", por_familia)
        self.assertIn("contactos", por_familia)
        for versiones in por_familia.values():
            self.assertEqual(versiones, sorted(versiones))
        self.assertIn("mejor_actual", releido)


class TestAdquisicionExterna(unittest.TestCase):
    PROGRAMA = """def resolver(entrada):
    import re
    m = re.search(r"convertir\\s+(\\d+(?:[.,]\\d+)?)", entrada, re.I)
    t = re.search(r"tasa\\s*[:=]?\\s*(\\d+(?:[.,]\\d+)?)", entrada, re.I)
    if not m or not t:
        return {}
    return {"importe": round(float(m.group(1).replace(",", ".")) * float(t.group(1).replace(",", ".")), 2)}
"""

    def test_repertorio_no_resuelve_la_familia(self):
        from micelio.habitat import adquisicion
        solo = adquisicion.evolucion_solo()
        self.assertLess(solo["reservado"], adquisicion.UMBRAL)

    def test_adquisicion_con_especialista_simulado(self):
        from micelio.habitat import adquisicion
        def consultor(prompt, preferido=None):
            return {"texto": "```python\n" + self.PROGRAMA + "```",
                    "modelo": "stub", "proveedor": "deepseek"}
        registro = adquisicion.ejecutar(os.path.join(BASE, "adquisicion"),
                                        consultar=consultor)
        self.assertGreaterEqual(registro["cumplidas"], 11, registro["condiciones"])
        self.assertEqual(registro["veredicto"],
                         "adquisicion_externa_funcional")
        self.assertTrue(registro["condiciones"]["1_repertorio_no_basta"])
        self.assertTrue(registro["condiciones"]["7_registrada_con_procedencia"])
        self.assertTrue(registro["condiciones"]["8_transferida_y_ejecutada"])


class TestChronosV0(unittest.TestCase):
    def setUp(self):
        from micelio.habitat import chronos
        self.ch = chronos
        self.raiz = os.path.join(BASE, "chronos")
        import shutil
        shutil.rmtree(self.raiz, ignore_errors=True)
        os.makedirs(self.raiz, exist_ok=True)

    def test_diario_reanuda_sin_repetir_pasos(self):
        diario = self.ch.Diario(os.path.join(self.raiz, "diario.jsonl"))
        efectos = []
        entrada = {"cantidad": 2, "precio": 5.0}
        self.assertFalse(self.ch._correr_mision_chronos(
            diario, "m-1", entrada, efectos, caer_en="validar")["completada"])
        reanudado = self.ch._correr_mision_chronos(diario, "m-1", entrada, efectos)
        self.assertTrue(reanudado["completada"])
        self.assertEqual(diario.repeticiones, 1)
        # releer desde disco no repite nada
        desde_disco = self.ch.Diario(os.path.join(self.raiz, "diario.jsonl"))
        self.ch._correr_mision_chronos(desde_disco, "m-1", entrada, efectos)
        self.assertEqual(desde_disco.repeticiones, 5)

    def test_planificador_por_vencimiento_y_persistencia(self):
        planificador = self.ch.Planificador(os.path.join(self.raiz, "prog.json"))
        for indice in range(50):
            planificador.programar("t-%02d" % indice, 1000.0 + (indice - 5))
        vencidas = planificador.vencidas(1000.0)
        self.assertEqual(len(vencidas), 6)
        releido = self.ch.Planificador(os.path.join(self.raiz, "prog.json"))
        self.assertEqual(len(releido.vencidas(1000.0)), 6)

    def test_dueno_unico_y_supervisor_degrada(self):
        ruta = os.path.join(self.raiz, "owner.json")
        a = self.ch.Dueno(ruta, "a", ttl=5.0)
        b = self.ch.Dueno(ruta, "b", ttl=5.0)
        self.assertTrue(a.adquirir(ahora=1000.0))
        self.assertFalse(b.adquirir(ahora=1001.0))
        self.assertTrue(a.adquirir(ahora=1006.0))
        supervisor = self.ch.Supervisor(max_reinicios=3, ventana_s=60.0)
        estados = [supervisor.fallo("x", ahora=1000.0 + i) for i in range(5)]
        self.assertTrue(estados[2]["reintentar"])
        self.assertTrue(estados[3]["degradada"])

    def test_subasta_contract_net(self):
        subasta = self.ch.Subasta()
        subasta.anunciar("leer", "lectura")
        subasta.ofertar("leer", "lectora", 0.9, 1.0)
        subasta.ofertar("leer", "archivadora", 0.6, 0.5)
        self.assertEqual(subasta.adjudicar("leer")["colonia"], "lectora")
        subasta.anunciar("guardar", "archivo")
        subasta.ofertar("guardar", "lectora", 0.55, 1.0)
        subasta.ofertar("guardar", "archivadora", 0.95, 2.0)
        self.assertEqual(subasta.adjudicar("guardar")["colonia"], "archivadora")

    def test_experimento_chronos(self):
        registro = self.ch.ejecutar(os.path.join(self.raiz, "exp"))
        self.assertGreaterEqual(registro["cumplidas"], 11, registro["condiciones"])
        self.assertEqual(registro["veredicto"], "chronos_v0_funcional")


if __name__ == "__main__":
    unittest.main()
