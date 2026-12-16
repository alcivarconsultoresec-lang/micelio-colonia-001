"""Pruebas de integración del hábitat central con Freqtrade."""
import os
import tempfile
import unittest

from micelio.habitat.freqtrade import HabitatFreqtrade


class ClienteMercadoFalso:
    def __init__(self):
        self.open = {}

    def estado(self):
        return {"conectado": True, "dry_run": True, "estado": "running"}

    def _exigir_simulacion(self):
        return {
            "dry_run": True, "runmode": "dry_run", "state": "running",
            "force_entry_enable": True, "trading_mode": "spot",
            "short_allowed": False,
        }

    def _request(self, path, method="GET", payload=None):
        if path == "/whitelist":
            return {"whitelist": ["BTC/USDT", "ETH/USDT"]}
        if path == "/status":
            return list(self.open.values())
        if path == "/trades":
            return {"trades": []}
        raise AssertionError(path)

    def abrir(self, pair, stake_amount, tag, side="long"):
        trade_id = 41 if pair == "BTC/USDT" else 42
        self.open[pair] = {
            "trade_id": trade_id, "pair": pair,
            "enter_tag": tag, "is_open": True,
        }
        return {"trade_id": trade_id}

    def cerrar(self, trade_id):
        return {"result": "exit queued"}


class HabitatFreqtradeTests(unittest.TestCase):
    def test_registra_dos_colonias_no_duplica_al_reiniciar(self):
        with tempfile.TemporaryDirectory() as tmp:
            client = ClienteMercadoFalso()
            first = HabitatFreqtrade(tmp, client=client)
            ids = dict(first.mapa)
            self.assertEqual(len(first.habitat.colonias()), 2)
            second = HabitatFreqtrade(tmp, client=client)
            self.assertEqual(second.mapa, ids)
            self.assertEqual(len(second.habitat.colonias()), 2)

    def test_ciclo_registra_eventos_y_checkpoint_en_habitat(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = HabitatFreqtrade(tmp, client=ClienteMercadoFalso())
            alfa, beta = app.colonia.esporas
            alfa.epsilon = beta.epsilon = 0.0
            state = alfa.state(100.0, 100.01)
            alfa.q[state] = {"WAIT": -1.0, "BUY": 2.0, "CLOSE": -1.0}
            checkpoint = app.ciclo({
                "BTCUSDT": (100.0, 100.01),
                "ETHUSDT": (200.0, 200.01),
            })
            self.assertEqual(checkpoint["ciclo"], 1)
            self.assertEqual(len(checkpoint["ultimo_resultado"]), 2)
            self.assertEqual(alfa.entries, 1)
            self.assertTrue(any(
                event["tipo"] == "freqtrade_espora"
                for event in app.habitat.eventos()
            ))
            self.assertTrue(os.path.exists(
                os.path.join(tmp, "integraciones", "freqtrade", "colonias.json")
            ))

    def test_estado_y_observatorio_exponen_habitat_y_mercado(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = HabitatFreqtrade(tmp, client=ClienteMercadoFalso())
            state = app.estado()
            self.assertEqual(state["totales"]["colonias"], 2)
            self.assertEqual(state["mercado"]["plataforma"], "Freqtrade")
            self.assertEqual(len(state["mercado"]["esporas"]), 2)
            destination = os.path.join(tmp, "observatorio.html")
            app.generar_observatorio(destination, consultar_plataforma=False)
            self.assertTrue(os.path.exists(destination))
            self.assertIn("MICELIO", open(destination, encoding="utf-8").read())


    def test_buzon_persistente_intercambia_leccion_entre_colonias(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = HabitatFreqtrade(tmp, client=ClienteMercadoFalso())
            ruta = app.enviar_mensaje(
                "alfa", "beta", "prueba", {"capacidad": "extraccion"}
            )
            self.assertTrue(os.path.isfile(ruta))
            recibidos = app.recibir_mensajes("beta")
            self.assertEqual(len(recibidos), 1)
            memoria = app.habitat._memoria(app.mapa["beta"])
            self.assertEqual(
                memoria["lecciones"][-1]["leccion"]["tipo"],
                "mensaje_intercolonia",
            )
            self.assertEqual(app.buzones["beta"].recibir(), [])

    def test_ciclo_entrega_lecciones_al_buzon_de_la_otra_colonia(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = HabitatFreqtrade(tmp, client=ClienteMercadoFalso())
            app.habitat.aprender(app.mapa["alfa"], "patron de mercado observado")
            app._intercambiar_lecciones()
            # El segundo ciclo de intercambio consume el mensaje persistido.
            app._intercambiar_lecciones()
            app._intercambiar_lecciones()
            memoria_beta = app.habitat._memoria(app.mapa["beta"])
            recibidas = [
                item for item in memoria_beta["lecciones"]
                if isinstance(item.get("leccion"), dict)
                and item["leccion"].get("tipo") == "mensaje_intercolonia"
            ]
            self.assertEqual(len(recibidas), 1)
            self.assertEqual(
                recibidas[0]["leccion"]["cuerpo"]["leccion"],
                "patron de mercado observado",
            )
            memoria_alfa = app.habitat._memoria(app.mapa["alfa"])
            ecos = [
                item for item in memoria_alfa["lecciones"]
                if isinstance(item.get("leccion"), dict)
                and item["leccion"].get("tipo") == "mensaje_intercolonia"
            ]
            self.assertEqual(ecos, [])

    def test_recurso_compartido_tiene_dueno_unico_y_transferencia(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = HabitatFreqtrade(tmp, client=ClienteMercadoFalso())
            primero = app.adquirir_recurso("cpu-lab", "alfa", ttl=60)
            segundo = app.adquirir_recurso("cpu-lab", "beta", ttl=60)
            self.assertTrue(primero["obtenido"])
            self.assertFalse(segundo["obtenido"])
            cambio = app.transferir_recurso("cpu-lab", "beta")
            self.assertTrue(cambio["transferido"])
            self.assertEqual(cambio["estado"]["colonia"], app.mapa["beta"])
            self.assertFalse(app.liberar_recurso("cpu-lab", "alfa"))
            self.assertTrue(app.liberar_recurso("cpu-lab", "beta"))

    def test_transferencia_capacidad_entre_colonias(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = HabitatFreqtrade(tmp, client=ClienteMercadoFalso())
            mision = app.encolar_mision("programar_extraccion", espora="alfa")
            resultado = app.procesar_misiones(limite=1)[0]
            self.assertEqual(resultado["estado"], "completada")
            herramienta = resultado["resultado"]["herramienta"]
            transferida = app.transferir_capacidad("alfa", "beta", herramienta)
            self.assertTrue(transferida["ok"])
            self.assertTrue(any(
                item["id"] == herramienta
                for item in app.habitat.capacidades_de(app.mapa["beta"])
            ))

    def test_stress_lab_existente_se_ejecuta_como_mision_y_persiste_datos(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = HabitatFreqtrade(tmp, client=ClienteMercadoFalso())
            app.encolar_mision(
                "estres_ejecutar", espora="beta",
                parametros={"semillas": 1},
            )
            resultado = app.procesar_misiones(limite=1)[0]
            self.assertEqual(resultado["estado"], "completada")
            datos = resultado["resultado"]
            self.assertTrue(datos["ok"])
            self.assertEqual(datos["resumen"]["total_ensayos"], 6)
            self.assertTrue(os.path.isfile(
                os.path.join(datos["directorio"], "ensayos.jsonl")
            ))
            self.assertTrue(os.path.isfile(
                os.path.join(datos["directorio"], "resumen.json")
            ))
            self.assertTrue(any(
                event["tipo"] == "resultado_stress_lab"
                for event in app.habitat.tablero.todo()
            ))

    def test_game001_se_ejecuta_como_mision_de_colonia_y_persiste_modelo(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = HabitatFreqtrade(tmp, client=ClienteMercadoFalso())
            app.encolar_mision(
                "game001_entrenar", espora="alfa",
                parametros={"episodios": 1, "eval_semillas": 2},
            )
            resultado = app.procesar_misiones(limite=1)[0]
            self.assertEqual(resultado["estado"], "completada")
            datos = resultado["resultado"]
            self.assertTrue(datos["ok"])
            self.assertEqual(datos["comparacion"]["episodios"], 1)
            self.assertEqual(datos["comparacion"]["eval_semillas"], 2)
            self.assertTrue(os.path.isfile(datos["modelo"]))
            self.assertTrue(any(
                event["tipo"] == "resultado_game001"
                for event in app.habitat.tablero.todo()
            ))

    def test_misiones_nativas_persisten_y_se_ejecutan_en_colonia(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = HabitatFreqtrade(tmp, client=ClienteMercadoFalso())
            mision = app.encolar_mision("programar_extraccion", espora="alfa")
            self.assertEqual(mision["estado"], "pendiente")
            self.assertEqual(app.estado()["misiones"]["pendientes"], 1)

            # Simula reinicio: la misión debe sobrevivir en el Planificador nativo.
            reanudado = HabitatFreqtrade(tmp, client=ClienteMercadoFalso())
            self.assertEqual(reanudado.estado()["misiones"]["pendientes"], 1)
            resultados = reanudado.procesar_misiones(limite=1)
            self.assertEqual(resultados[0]["estado"], "completada")
            colonia_id = reanudado.mapa["alfa"]
            capacidades = reanudado.habitat.capacidades_de(colonia_id)
            self.assertEqual(len(capacidades), 1)
            self.assertEqual(reanudado.estado()["misiones"]["pendientes"], 0)
            diario = os.path.join(tmp, "chronos", "diario.jsonl")
            self.assertTrue(os.path.isfile(diario))
            with open(diario, encoding="utf-8") as handle:
                registros = [linea for linea in handle if linea.strip()]
            self.assertTrue(any('"paso": "despachar"' in linea for linea in registros))

    def test_cooperacion_compone_transfiere_y_ejecuta_capacidad_en_beta(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = HabitatFreqtrade(tmp, client=ClienteMercadoFalso())
            app.encolar_mision("programar_extraccion", espora="alfa")
            app.encolar_mision("programar_clasificacion", espora="beta")
            for _ in range(2):
                resultado = app.procesar_misiones(limite=1)[0]
                self.assertEqual(resultado["estado"], "completada")
                self.assertTrue(resultado["resultado"]["ok"])

            app.encolar_mision("cooperar_capacidades", espora="alfa",
                               parametros={"origen": "alfa", "destino": "beta"})
            cooperacion = app.procesar_misiones(limite=1)[0]
            self.assertEqual(cooperacion["estado"], "completada", cooperacion)
            datos = cooperacion["resultado"]
            self.assertTrue(datos["ok"], datos)
            self.assertTrue(datos["verificacion"]["ok"])
            self.assertTrue(datos["transferencia"]["verificada"])
            self.assertIn("campos", datos["ejecucion_destino"])
            capacidades_beta = app.habitat.capacidades_de(app.mapa["beta"])
            self.assertTrue(any(
                item["id"] == datos["herramienta"] and item["tipo"] == "composicion"
                for item in capacidades_beta
            ))
            self.assertTrue(any(
                event["tipo"] == "cooperacion_capacidades_completada"
                for event in app.habitat.eventos()
            ))
            memoria_beta = app.habitat._memoria(app.mapa["beta"])
            self.assertTrue(any(
                isinstance(item.get("leccion"), dict)
                and item["leccion"].get("tipo") == "capacidad_compuesta_recibida"
                for item in memoria_beta["lecciones"]
            ))

    def test_mision_fallida_no_se_reintenta_en_cada_ciclo(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = HabitatFreqtrade(tmp, client=ClienteMercadoFalso())
            mision = app.encolar_mision("tipo_inexistente", espora="alfa")

            primero = app.procesar_misiones(limite=1)
            self.assertEqual(primero[0]["estado"], "fallida")
            self.assertEqual(mision["intentos"], 1)
            self.assertEqual(app.estado()["misiones"]["pendientes"], 0)

            # Los ciclos siguientes no vuelven a ejecutar ni cuentan la misión.
            self.assertEqual(app.procesar_misiones(limite=1), [])
            self.assertEqual(mision["intentos"], 1)


if ( __name__ == "__main__" ):
    unittest.main()
