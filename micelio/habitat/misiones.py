"""Planificador de misiones del hábitat, con estado persistente y reanudable.

Las misiones se guardan en disco antes de ejecutarse. Si el proceso se interrumpe,
al reactivar el hábitat las misiones pendientes continúan donde estaban.
"""

import json
import os
import time

from . import programador, chronos


def _fecha():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


class Planificador:
    def __init__(self, habitat):
        self.habitat = habitat
        self.ruta = os.path.join(habitat.raiz, "misiones.json")
        self._misiones = self._leer()
        self.diario = chronos.Diario(os.path.join(habitat.raiz, "chronos", "diario.jsonl"))

    def _leer(self):
        try:
            with open(self.ruta, "r", encoding="utf-8") as handle:
                return json.load(handle)
        except (OSError, json.JSONDecodeError):
            return {"misiones": []}

    def _guardar(self):
        temporal = self.ruta + ".tmp"
        with open(temporal, "w", encoding="utf-8") as handle:
            json.dump(self._misiones, handle, indent=2, ensure_ascii=False)
        os.replace(temporal, self.ruta)

    def encolar(self, tipo, colonia_id, parametros=None):
        mision = {"id": "mis-%s" % (len(self._misiones["misiones"]) + 1),
                  "tipo": tipo, "colonia": colonia_id,
                  "parametros": parametros or {}, "estado": "pendiente",
                  "creada": _fecha(), "intentos": 0}
        self._misiones["misiones"].append(mision)
        self._guardar()
        self.habitat.evento("mision_encolada", {"mision": mision["id"], "tipo": tipo})
        return mision

    def pendientes(self):
        # Solo las pendientes nuevas y las que quedaron interrumpidas se despachan.
        # Una misión fallida es terminal: reintentarla en cada ciclo residente
        # repetiría indefinidamente el mismo fallo (CHRONOS conserva su salida).
        return [m for m in self._misiones["misiones"]
                if m.get("estado") in ("pendiente", "ejecutando")]

    def procesar(self, limite=None):
        resultados = []
        for mision in self.pendientes():
            if limite is not None and len(resultados) >= limite:
                break
            resultados.append(self._ejecutar(mision))
        return resultados

    def _ejecutar(self, mision):
        mision["intentos"] += 1
        mision["estado"] = "ejecutando"
        self._guardar()
        try:
            # Si el proceso cayó después de ejecutar el paso pero antes de
            # guardar misiones.json, el diario evita repetir sus efectos.
            resultado = self.diario.ejecutar(
                mision["id"], "despachar", lambda: self._despachar(mision), []
            )
            mision["estado"] = "completada" if resultado.get("ok") else "fallida"
            mision["resultado"] = resultado
            mision["completada"] = _fecha()
        except Exception as error:  # noqa: BLE001 - una mision fallida no detiene el habitat
            mision["estado"] = "fallida"
            mision["error"] = "%s: %s" % (type(error).__name__, error)
            resultado = {"ok": False, "error": mision["error"]}
        self._guardar()
        self.habitat.evento("mision_ejecutada",
                            {"mision": mision["id"], "tipo": mision["tipo"],
                             "estado": mision["estado"]})
        return {"mision": mision["id"], "tipo": mision["tipo"],
                "estado": mision["estado"], "resultado": resultado}

    def _despachar(self, mision):
        tipo = mision["tipo"]
        colonia = mision["colonia"]
        parametros = mision.get("parametros") or {}
        if tipo == "programar_extraccion":
            herramienta = programador.programar_extractor(colonia, parametros.get("espec"))
            verificacion = herramienta.verificar()
            self.habitat.registrar_herramienta(herramienta, colonia)
            self.habitat.aprender(colonia, "herramienta de extraccion programada")
            return {"ok": verificacion["ok"], "herramienta": herramienta.id,
                    "verificacion": verificacion, "hash": herramienta.hash}
        if tipo == "programar_clasificacion":
            herramienta = programador.programar_clasificador(colonia, parametros.get("espec"))
            verificacion = herramienta.verificar()
            self.habitat.registrar_herramienta(herramienta, colonia)
            self.habitat.aprender(colonia, "herramienta de clasificacion programada")
            return {"ok": verificacion["ok"], "herramienta": herramienta.id,
                    "verificacion": verificacion, "hash": herramienta.hash}
        if tipo == "programar_formateo":
            herramienta = programador.programar_formateador(
                colonia, parametros.get("espec"))
            verificacion = herramienta.verificar()
            self.habitat.registrar_herramienta(herramienta, colonia)
            self.habitat.aprender(colonia, "herramienta de formateo programada")
            return {"ok": verificacion["ok"], "herramienta": herramienta.id,
                    "verificacion": verificacion, "hash": herramienta.hash}
        if tipo == "programar_archivo":
            herramienta = programador.programar_archivador(
                colonia, parametros.get("espec"))
            verificacion = herramienta.verificar()
            self.habitat.registrar_herramienta(herramienta, colonia)
            self.habitat.aprender(colonia, "herramienta de archivo programada")
            return {"ok": verificacion["ok"], "herramienta": herramienta.id,
                    "verificacion": verificacion, "hash": herramienta.hash}
        if tipo == "programar_etiquetado":
            herramienta = programador.programar_etiquetador(
                colonia, parametros.get("espec"))
            verificacion = herramienta.verificar()
            self.habitat.registrar_herramienta(herramienta, colonia)
            self.habitat.aprender(colonia, "herramienta de etiquetado programada")
            return {"ok": verificacion["ok"], "herramienta": herramienta.id,
                    "verificacion": verificacion, "hash": herramienta.hash}
        if tipo == "cooperar_capacidades":
            # Alfa aporta extracción; beta, clasificación. Se sintetiza una
            # capacidad nueva en alfa, se transfiere y verifica en beta.
            # Resolver nombres visibles, IDs y alias de esporas al mismo
            # identificador persistente de colonia. El llamador puede hablar
            # en términos de "alfa"/"beta" aunque la colonia tenga un nombre
            # descriptivo distinto (p. ej. "espora-alfa").
            nombres = {}
            for colonia_dato in self.habitat.colonias():
                colonia_id = colonia_dato.get("id")
                nombre = colonia_dato.get("nombre")
                if nombre:
                    nombres[nombre] = colonia_id
                for espora in colonia_dato.get("esporas") or []:
                    alias = espora.get("id") if isinstance(espora, dict) else None
                    if alias:
                        nombres[alias] = colonia_id
            origen = parametros.get("origen", "alfa")
            destino = parametros.get("destino", "beta")
            if origen not in nombres or destino not in nombres:
                return {"ok": False, "error": "colonias de cooperación inexistentes",
                        "origen_solicitado": origen, "destino_solicitado": destino,
                        "alias_disponibles": sorted(nombres)}
            def buscar(nombre, tipo_capacidad):
                for dato in self.habitat.capacidades_de(nombres[nombre]):
                    if dato.get("tipo") == tipo_capacidad:
                        herramienta = self.habitat.herramienta(dato.get("id"))
                        if herramienta is not None:
                            return herramienta
                return None
            extractor = buscar(origen, "extraccion")
            clasificador = buscar(destino, "clasificacion")
            if extractor is None or clasificador is None:
                return {"ok": False, "error": "faltan capacidades base verificadas"}
            compuesta = programador.componer(nombres[origen], extractor, clasificador)
            verificacion = compuesta.verificar()
            if not verificacion["ok"]:
                return {"ok": False, "error": "falló la verificación de composición",
                        "verificacion": verificacion}
            self.habitat.registrar_herramienta(compuesta, nombres[origen])
            transferencia = self.habitat.transferir(nombres[origen], nombres[destino], compuesta.id)
            if not transferencia.get("ok") or not transferencia.get("verificada"):
                return {"ok": False, "error": "falló la transferencia",
                        "transferencia": transferencia, "herramienta": compuesta.id}
            entrada = {"texto": "Factura pedido: COOP-17 unidades: 3 precio: 12,5 total con IVA"}
            ejecucion = compuesta.ejecutar(entrada)
            if not ejecucion.ok or not ejecucion.salida:
                return {"ok": False, "error": "falló la ejecución posterior a transferencia",
                        "ejecucion": ejecucion.error}
            self.habitat.aprender(nombres[destino], {
                "tipo": "capacidad_compuesta_recibida", "herramienta": compuesta.id,
                "desde": nombres[origen], "salida_validada": ejecucion.salida})
            self.habitat.evento("cooperacion_capacidades_completada", {
                "origen": nombres[origen], "destino": nombres[destino],
                "herramienta": compuesta.id, "hash": compuesta.hash,
                "salida": ejecucion.salida})
            self.habitat.tablero.publicar("capacidad_compuesta_transferida", {
                "origen": nombres[origen], "destino": nombres[destino],
                "herramienta": compuesta.id, "hash": compuesta.hash,
                "salida": ejecucion.salida})
            return {"ok": True, "herramienta": compuesta.id,
                    "dependencias": compuesta.dependencias, "verificacion": verificacion,
                    "transferencia": transferencia, "ejecucion_destino": ejecucion.salida}
        if tipo == "cooperar_descubierto":
            # La necesidad declara contrato; el coordinador descubre proveedores
            # y combinaciones sin recibir nombres ni tipos de colonia.
            from .cooperacion import CoordinadorCooperacion
            coordinador = CoordinadorCooperacion(self.habitat)
            solicitud = coordinador.solicitar(
                colonia, parametros.get("contrato") or {},
                solicitud_id=parametros.get("solicitud_id"),
            )
            resultado = coordinador.cooperar(solicitud)
            if resultado.get("ok"):
                resultado["evaluacion"] = coordinador.evaluar(solicitud, resultado)
            return resultado
        if tipo == "transferir":
            resultado = self.habitat.transferir(parametros["origen"], colonia,
                                                parametros["herramienta"])
            return resultado
        if tipo == "componer":
            extraer = self.habitat.herramienta(parametros["extraer"])
            clasificar = self.habitat.herramienta(parametros["clasificar"])
            compuesta = programador.componer(colonia, extraer, clasificar)
            verificacion = compuesta.verificar()
            self.habitat.registrar_herramienta(compuesta, colonia)
            self.habitat.evento("composicion",
                                {"colonia": colonia, "herramienta": compuesta.id,
                                 "dependencias": compuesta.dependencias,
                                 "verificada": verificacion["ok"]})
            return {"ok": verificacion["ok"], "herramienta": compuesta.id,
                    "dependencias": compuesta.dependencias,
                    "verificacion": verificacion, "hash": compuesta.hash}
        if tipo == "estres_ejecutar":
            # Reutiliza el Stress Lab general existente; no lo reemplaza por
            # una prueba reducida. Los datos completos quedan en la colonia.
            from . import estres
            directorio = os.path.join(
                self.habitat._dir_colonia(colonia), "experimentos", "estres"
            )
            semillas = int(parametros.get("semillas", 2))
            if semillas < 1:
                return {"ok": False, "error": "semillas debe ser >= 1"}
            resumen = estres.ejecutar(semillas=semillas, raiz=directorio)
            resultado = {
                "tipo": "stress_lab",
                "semillas": semillas,
                "resumen": resumen,
                "directorio": directorio,
            }
            self.habitat.aprender(colonia, resultado)
            self.habitat.tablero.publicar("resultado_stress_lab", {
                "colonia": colonia, **resultado
            })
            self.habitat.evento("stress_lab_ejecutado", {
                "colonia": colonia, "ensayos": resumen["total_ensayos"],
                "fallidos": resumen["ensayos_fallidos"],
                "duracion_real_s": resumen["duracion_real_s"],
            })
            return {"ok": resumen["ensayos_fallidos"] == 0, **resultado}
        if tipo == "game001_entrenar":
            # GAME-001 sigue siendo un órgano existente: Habitat lo invoca como
            # entorno experimental y conserva modelo/resultados en la colonia.
            from ..game001 import train as game001_train
            directorio = os.path.join(
                self.habitat._dir_colonia(colonia), "aprendizajes", "game001"
            )
            os.makedirs(directorio, exist_ok=True)
            episodios = int(parametros.get("episodios", 10))
            semillas = int(parametros.get("eval_semillas", 5))
            if episodios < 1 or semillas < 1:
                return {"ok": False, "error": "episodios y eval_semillas deben ser >= 1"}
            game001_train.main([
                "--episodios", str(episodios),
                "--eval-semillas", str(semillas),
                "--salida", directorio,
            ])
            with open(os.path.join(directorio, "resultado.json"),
                      encoding="utf-8") as handle:
                comparacion = json.load(handle)["comparacion"]
            leccion = {
                "tipo": "game001_entrenamiento",
                "episodios": episodios,
                "comparacion": comparacion,
                "modelo": os.path.join(directorio, "modelo.json"),
            }
            self.habitat.aprender(colonia, leccion)
            self.habitat.tablero.publicar("resultado_game001", {
                "colonia": colonia, **leccion
            })
            self.habitat.evento("game001_entrenamiento", {
                "colonia": colonia, "comparacion": comparacion,
            })
            return {"ok": True, **leccion}
        if tipo == "usar":
            herramienta = self.habitat.herramienta(parametros["herramienta"])
            if herramienta is None:
                return {"ok": False, "error": "herramienta inexistente"}
            ejecucion = herramienta.ejecutar(parametros.get("entrada") or {})
            self.habitat.aprender(colonia, "uso de %s: %s" % (
                herramienta.id, "ok" if ejecucion.ok else ejecucion.error))
            return {"ok": ejecucion.ok, "salida": ejecucion.salida,
                    "error": ejecucion.error, "ms": ejecucion.duracion_ms}
        return {"ok": False, "error": "tipo de mision desconocido: %s" % tipo}
