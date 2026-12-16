"""Planificador de misiones del hábitat, con estado persistente y reanudable.

Las misiones se guardan en disco antes de ejecutarse. Si el proceso se interrumpe,
al reactivar el hábitat las misiones pendientes continúan donde estaban.
"""

import json
import os
import time

from . import programador


def _fecha():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


class Planificador:
    def __init__(self, habitat):
        self.habitat = habitat
        self.ruta = os.path.join(habitat.raiz, "misiones.json")
        self._misiones = self._leer()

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
        return [m for m in self._misiones["misiones"] if m["estado"] != "completada"]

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
            resultado = self._despachar(mision)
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
        if tipo == "publicar_microlenguaje":
            from . import lenguajes
            return lenguajes.publicar(self.habitat, colonia, parametros["paquete"])
        if tipo == "descubrir_microlenguaje":
            from . import lenguajes
            encontrados = lenguajes.descubrir(
                self.habitat, colonia, parametros.get("consulta"),
                limite=parametros.get("limite", 20))
            if parametros.get("importar", True) and encontrados:
                importados = [
                    lenguajes.importar(self.habitat, colonia, item)
                    for item in encontrados
                ]
            else:
                importados = []
            return {"ok": True, "descubiertos": encontrados,
                    "importados": importados}
        if tipo == "inferir_extension_microlenguaje":
            from . import lenguajes
            return lenguajes.inferir_extension_redondeo(
                self.habitat, colonia, parametros["huella_base"],
                parametros.get("ejemplos", []),
                parametros.get("casos_validacion", []))
        if tipo == "proponer_extension_microlenguaje":
            from . import lenguajes
            return lenguajes.proponer_extension(
                self.habitat, colonia, parametros["huella_base"],
                parametros["paquete"], parametros.get("casos_validacion", []))
        if tipo == "ejecutar_microlenguaje":
            from . import lenguajes
            salida = lenguajes.ejecutar(
                self.habitat, colonia, parametros["fingerprint"],
                parametros.get("contexto") or {})
            return {"ok": True, "salida": salida,
                    "fingerprint": parametros["fingerprint"]}
        if tipo == "usar":
            herramienta = self.habitat.herramienta(parametros["herramienta"])
            if herramienta is None:
                return {"ok": False, "error": "herramienta inexistente"}
            ejecucion = herramienta.ejecutar(parametros.get("entrada") or {})
            self.habitat.aprender(colonia, "uso de %s: %s" % (
                herramienta.id, "ok" if ejecucion.ok else ejecucion.error))
            return {"ok": ejecucion.ok, "salida": ejecucion.salida,
                    "error": ejecucion.error, "ms": ejecucion.duracion_ms}
        if tipo == "detectar_necesidad_capacidad":
            from . import cooperacion
            return cooperacion.detectar_necesidad(
                self.habitat, colonia, parametros.get("capacidad"),
                parametros.get("evidencia") or {},
                parametros.get("especialidades"),
                parametros.get("umbral", 0.8))
        if tipo == "descubrir_necesidades":
            from . import cooperacion
            return {"ok": True, "necesidades": cooperacion.descubrir_necesidades(
                self.habitat, colonia, parametros.get("especialidades"),
                parametros.get("limite", 20))}
        if tipo == "ofrecer_capacidad":
            from . import cooperacion
            return cooperacion.ofrecer_capacidad(
                self.habitat, colonia, parametros["solicitud_id"],
                parametros["herramienta"])
        if tipo == "evaluar_transferencia_cooperativa":
            from . import cooperacion
            return cooperacion.evaluar_y_transferir(
                self.habitat, colonia, parametros["solicitud_id"],
                parametros["oferta_id"], parametros.get("casos_holdout", []))
        if tipo == "ejecutar_feedback_capacidad":
            from . import cooperacion
            return cooperacion.ejecutar_y_devolver_feedback(
                self.habitat, colonia, parametros["herramienta"],
                parametros.get("entrada") or {}, parametros.get("esperado"))
        return {"ok": False, "error": "tipo de mision desconocido: %s" % tipo}
