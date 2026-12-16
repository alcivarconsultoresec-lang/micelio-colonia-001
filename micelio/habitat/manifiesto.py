"""Manifiesto de una capacidad/herramienta heredable.

Una capacidad es un artefacto ejecutable con contrato, dependencias, procedencia,
hash, pruebas y límites. No es una descripción.
"""

import hashlib
import json
import os

from . import sandbox

VERSION_MANIFIESTO = 1


class Herramienta:
    def __init__(self, identificador, nombre, tipo, codigo, contrato,
                 procedencia, dependencias=None, pruebas=None, version=VERSION_MANIFIESTO,
                 etiquetas=None, timeout=5.0, runtime="python-sandbox",
                 casos_holdout=None, casos_uso=None):
        if not callable(codigo) and "def main(" not in (codigo or ""):
            raise ValueError("el artefacto no define main(entrada)")
        self.id = identificador
        self.nombre = nombre
        self.tipo = tipo
        self.codigo = codigo
        self.contrato = contrato
        self.procedencia = dict(procedencia)
        self.dependencias = list(dependencias or [])
        self.pruebas = list(pruebas or [])
        self.casos_holdout = list(casos_holdout or [])
        self.casos_uso = list(casos_uso or [])
        self.version = version
        self.etiquetas = list(etiquetas or [])
        self.timeout = timeout
        self.runtime = runtime
        self.permisos = ["sin-red", "sin-sistema", "solo-lectura-entrada"]
        self.limites = {"timeout_s": timeout, "memoria": "no impuesta"}
        self.coste_estimado = 0.0
        self.consumo_real = {"ejecuciones": 0, "ms_ultima": None, "ms_total": 0}
        self.historial = [{"evento": "creada", "cuando": procedencia.get("fecha"),
                           "procedencia": procedencia.get("origen")}]
        self.descendencia = []
        self.hash = self._hash()

    def _hash(self):
        datos = {"codigo": self.codigo, "contrato": self.contrato,
                 "dependencias": self.dependencias, "version": self.version}
        # Mantiene compatibilidad de hash con manifiestos históricos sin holdout.
        if self.casos_holdout:
            datos["casos_holdout"] = self.casos_holdout
        if self.casos_uso:
            datos["casos_uso"] = self.casos_uso
        base = json.dumps(datos, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(base.encode("utf-8")).hexdigest()

    # -- ejecución ---------------------------------------------------------
    def ejecutar(self, entrada):
        resultado = sandbox.ejecutar(self.codigo, entrada, timeout=self.timeout)
        self.consumo_real["ejecuciones"] += 1
        self.consumo_real["ms_ultima"] = resultado.duracion_ms
        self.consumo_real["ms_total"] += resultado.duracion_ms
        return resultado

    def verificar(self):
        """Ejecuta las pruebas del propio artefacto en el sandbox."""
        resultados = []
        for caso in self.pruebas:
            resultado = self.ejecutar(caso.get("entrada") or {})
            esperado = caso.get("salida")
            resultados.append({"caso": caso.get("nombre"),
                               "ok": resultado.ok and resultado.salida == esperado,
                               "obtenido": resultado.salida,
                               "error": resultado.error})
        return {"ok": all(r["ok"] for r in resultados) if resultados else False,
                "resultados": resultados}

    # -- serialización -----------------------------------------------------
    def a_json(self):
        return {"id": self.id, "nombre": self.nombre, "tipo": self.tipo,
                "version": self.version, "codigo": self.codigo,
                "contrato": self.contrato, "procedencia": self.procedencia,
                "dependencias": self.dependencias, "pruebas": self.pruebas,
                "casos_holdout": self.casos_holdout,
                "casos_uso": self.casos_uso,
                "etiquetas": self.etiquetas, "runtime": self.runtime,
                "permisos": self.permisos, "limites": self.limites,
                "coste_estimado": self.coste_estimado,
                "consumo_real": self.consumo_real, "historial": self.historial,
                "descendencia": self.descendencia, "hash": self.hash}

    def guardar(self, raiz):
        os.makedirs(raiz, exist_ok=True)
        ruta = os.path.join(raiz, "%s.json" % self.id)
        with open(ruta, "w", encoding="utf-8") as handle:
            json.dump(self.a_json(), handle, indent=2, ensure_ascii=False)
        return ruta

    @classmethod
    def cargar(cls, ruta):
        with open(ruta, "r", encoding="utf-8") as handle:
            datos = json.load(handle)
        herramienta = cls(datos["id"], datos["nombre"], datos["tipo"], datos["codigo"],
                          datos["contrato"], datos["procedencia"],
                          datos.get("dependencias"), datos.get("pruebas"),
                          datos.get("version", 1), datos.get("etiquetas"),
                          datos.get("timeout_s", datos.get("limites", {}).get("timeout_s", 5.0)),
                          datos.get("runtime", "python-sandbox"),
                          datos.get("casos_holdout"), datos.get("casos_uso"))
        herramienta.hash = datos["hash"]
        herramienta.historial = datos.get("historial") or herramienta.historial
        herramienta.descendencia = datos.get("descendencia") or []
        herramienta.consumo_real = datos.get("consumo_real") or herramienta.consumo_real
        return herramienta

    def anotar(self, evento, detalle=None):
        import time
        self.historial.append({"evento": evento,
                               "cuando": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                               "detalle": detalle})
