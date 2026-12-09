"""Núcleo del hábitat: identidad, colonias, recursos, memoria, eventos y ciclos.

Todo el estado vive en disco (JSON + eventos append-only) y se puede recuperar
tras una interrupción. Cada colonia tiene su propio directorio, memoria y buzón,
y ejecuta los artefactos en el sandbox de procesos.
"""

import json
import os
import shutil
import time
import uuid

from . import comunicacion, sandbox
from .manifiesto import Herramienta

VERSION = "1.0"


class Habitat:
    def __init__(self, raiz, nombre="micelio-habitat-001"):
        self.raiz = os.path.abspath(raiz)
        self.nombre = nombre
        self.rutas = {
            "identidad": os.path.join(self.raiz, "identidad.json"),
            "recursos": os.path.join(self.raiz, "recursos.json"),
            "colonias": os.path.join(self.raiz, "colonias"),
            "herramientas": os.path.join(self.raiz, "herramientas"),
            "eventos": os.path.join(self.raiz, "eventos.jsonl"),
            "checkpoint": os.path.join(self.raiz, "checkpoint.json"),
            "tablero": os.path.join(self.raiz, "tablero.json"),
        }
        os.makedirs(self.rutas["colonias"], exist_ok=True)
        os.makedirs(self.rutas["herramientas"], exist_ok=True)
        if not os.path.exists(self.rutas["identidad"]):
            self._crear_identidad()
        self.tablero = comunicacion.Tablero(self.rutas["tablero"])

    # -- identidad y recursos ---------------------------------------------
    def _crear_identidad(self):
        identidad = {"id": "hab-%s" % uuid.uuid4().hex[:10], "nombre": self.nombre,
                     "version": VERSION, "creado": self._ahora(),
                     "runtime": "python-%d.%d" % __import__("sys").version_info[:2],
                     "sandbox": "proceso-aislado", "permisos": ["sin-red", "sin-sistema"],
                     "limites": {"max_colonias": 64, "max_herramientas": 512,
                                 "timeout_ejecucion_s": 5.0}}
        self._escribir(self.rutas["identidad"], identidad)
        self._escribir(self.rutas["recursos"], self._descubrir_recursos())

    def _descubrir_recursos(self):
        try:
            libre = shutil.disk_usage(self.raiz).free
        except OSError:
            libre = 0
        return {"cpu": os.cpu_count() or 1, "disco_libre_bytes": libre,
                "runtimes": ["python-sandbox"], "red": os.getenv("MICELIO_ALLOW_NETWORK", "0") == "1",
                "coste_usd": 0.0, "fuente": os.getenv("HABITAT_FUENTE", "local"),
                "actualizado": self._ahora()}

    @staticmethod
    def _ahora():
        return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    @staticmethod
    def _escribir(ruta, datos):
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        temporal = ruta + ".tmp"
        with open(temporal, "w", encoding="utf-8") as handle:
            json.dump(datos, handle, indent=2, ensure_ascii=False)
        os.replace(temporal, ruta)

    def _leer(self, ruta, defecto=None):
        try:
            with open(ruta, "r", encoding="utf-8") as handle:
                return json.load(handle)
        except (OSError, json.JSONDecodeError):
            return defecto

    def evento(self, tipo, datos):
        registro = {"cuando": self._ahora(), "tipo": tipo, "datos": datos}
        with open(self.rutas["eventos"], "a", encoding="utf-8") as handle:
            handle.write(json.dumps(registro, ensure_ascii=False) + "\n")
        return registro

    def eventos(self, limite=200):
        if not os.path.exists(self.rutas["eventos"]):
            return []
        with open(self.rutas["eventos"], "r", encoding="utf-8") as handle:
            lineas = handle.readlines()[-limite:]
        salida = []
        for linea in lineas:
            try:
                salida.append(json.loads(linea))
            except json.JSONDecodeError:
                continue
        return salida

    # -- colonias ----------------------------------------------------------
    def _dir_colonia(self, colonia_id):
        return os.path.join(self.rutas["colonias"], colonia_id)

    def crear_colonia(self, nombre, especialidades, esporas=None):
        identificador = "col-%s" % uuid.uuid4().hex[:8]
        directorio = self._dir_colonia(identificador)
        os.makedirs(os.path.join(directorio, "capacidades"), exist_ok=True)
        os.makedirs(os.path.join(directorio, "buzon"), exist_ok=True)
        identidad = {"id": identificador, "nombre": nombre,
                     "especialidades": list(especialidades), "creada": self._ahora(),
                     "esporas": esporas or [{"id": "esp-%s" % uuid.uuid4().hex[:8],
                                             "mision": None}],
                     "estado": "activa"}
        self._escribir(os.path.join(directorio, "identidad.json"), identidad)
        self._escribir(os.path.join(directorio, "memoria.json"),
                       {"conocimiento": [], "lecciones": [], "misiones": []})
        self.evento("colonia_creada", {"colonia": identificador, "nombre": nombre,
                                       "especialidades": identidad["especialidades"]})
        return identidad

    def colonias(self):
        salida = []
        for nombre in sorted(os.listdir(self.rutas["colonias"])):
            identidad = self._leer(os.path.join(self.rutas["colonias"], nombre,
                                                "identidad.json"))
            if identidad:
                salida.append(identidad)
        return salida

    def capacidades_de(self, colonia_id):
        directorio = os.path.join(self._dir_colonia(colonia_id), "capacidades")
        salida = []
        for nombre in sorted(os.listdir(directorio)):
            if nombre.endswith(".json"):
                datos = self._leer(os.path.join(directorio, nombre))
                if datos:
                    salida.append(datos)
        return salida

    def _memoria(self, colonia_id):
        ruta = os.path.join(self._dir_colonia(colonia_id), "memoria.json")
        return self._leer(ruta, {"conocimiento": [], "lecciones": [], "misiones": []})

    def _guardar_memoria(self, colonia_id, memoria):
        self._escribir(os.path.join(self._dir_colonia(colonia_id), "memoria.json"),
                       memoria)

    def aprender(self, colonia_id, leccion):
        memoria = self._memoria(colonia_id)
        memoria.setdefault("lecciones", []).append(
            {"cuando": self._ahora(), "leccion": leccion})
        self._guardar_memoria(colonia_id, memoria)

    # -- herramientas ------------------------------------------------------
    def registrar_herramienta(self, herramienta, colonia_id=None):
        ruta = herramienta.guardar(self.rutas["herramientas"])
        self.evento("herramienta_registrada",
                    {"herramienta": herramienta.id, "tipo": herramienta.tipo,
                     "hash": herramienta.hash, "colonia": colonia_id})
        if colonia_id:
            self.instalar(colonia_id, herramienta, origen="registro")
        return ruta

    def _ruta_herramienta(self, herramienta_id):
        return os.path.join(self.rutas["herramientas"], "%s.json" % herramienta_id)

    def herramienta(self, herramienta_id):
        ruta = self._ruta_herramienta(herramienta_id)
        if not os.path.exists(ruta):
            return None
        return Herramienta.cargar(ruta)

    def instalar(self, colonia_id, herramienta, origen="transferencia"):
        """Instala el artefacto en la colonia y lo EJECUTA para verificarlo."""
        verificación = herramienta.verificar()
        destino = os.path.join(self._dir_colonia(colonia_id), "capacidades",
                               "%s.json" % herramienta.id)
        self._escribir(destino, herramienta.a_json())
        memoria = self._memoria(colonia_id)
        memoria.setdefault("conocimiento", []).append(
            {"cuando": self._ahora(), "herramienta": herramienta.id,
             "origen": origen, "hash": herramienta.hash,
             "verificada": verificación["ok"]})
        self._guardar_memoria(colonia_id, memoria)
        self.evento("capacidad_instalada",
                    {"colonia": colonia_id, "herramienta": herramienta.id,
                     "origen": origen, "verificada": verificación["ok"]})
        return verificación

    def transferir(self, origen_id, destino_id, herramienta_id):
        """Transferencia real: lee el artefacto del origen, lo ejecuta en el
        destino y solo lo instala si funciona allí."""
        herramienta = self.herramienta(herramienta_id)
        if herramienta is None:
            return {"ok": False, "motivo": "herramienta inexistente"}
        # se prueba con el primer caso declarado por el propio artefacto: un texto
        # generico puede no cumplir su contrato y rechazar una transferencia valida
        if herramienta.pruebas:
            entrada_prueba = herramienta.pruebas[0].get("entrada") or {}
        else:
            entrada_prueba = {"texto": "prueba de transferencia"}
        ejecución = herramienta.ejecutar(entrada_prueba)
        if not ejecución.ok:
            return {"ok": False, "motivo": "el artefacto no ejecuta",
                    "error": ejecución.error}
        verificación = self.instalar(destino_id, herramienta, origen=origen_id)
        self.tablero.publicar("transferencia", {
            "herramienta": herramienta.id, "desde": origen_id, "hacia": destino_id,
            "hash": herramienta.hash})
        return {"ok": True, "ejecutada_en_destino": ejecución.ok,
                "verificada": verificación["ok"],
                "duracion_ms": ejecución.duracion_ms}

    # -- misiones ----------------------------------------------------------
    def misiones(self, colonia_id):
        return self._memoria(colonia_id).get("misiones", [])

    def guardar_misiones(self, colonia_id, misiones):
        memoria = self._memoria(colonia_id)
        memoria["misiones"] = misiones
        self._guardar_memoria(colonia_id, memoria)

    # -- ciclo y checkpoints ----------------------------------------------
    def ciclo(self, ejecutable):
        """Avanza un ciclo delegando en el planificador; guarda checkpoint."""
        resultado = ejecutable(self)
        estado = self._leer(self.rutas["checkpoint"], {"ciclo": 0}) or {"ciclo": 0}
        estado["ciclo"] = int(estado.get("ciclo", 0)) + 1
        estado["actualizado"] = self._ahora()
        estado["ultimo_resultado"] = resultado
        self._escribir(self.rutas["checkpoint"], estado)
        self.evento("ciclo", {"ciclo": estado["ciclo"],
                              "resultado": resultado})
        return estado

    def checkpoint(self):
        return self._leer(self.rutas["checkpoint"], {"ciclo": 0})

    def recursos(self):
        return self._leer(self.rutas["recursos"], {})

    # -- estado para el observatorio --------------------------------------
    def estado(self):
        colonias = self.colonias()
        herramientas = []
        for nombre in sorted(os.listdir(self.rutas["herramientas"])):
            if nombre.endswith(".json"):
                datos = self._leer(os.path.join(self.rutas["herramientas"], nombre))
                if datos:
                    herramientas.append(datos)
        eventos = self.eventos(500)
        return {
            "habitat": self._leer(self.rutas["identidad"], {}),
            "recursos": self.recursos(),
            "checkpoint": self.checkpoint(),
            "colonias": [{"id": c["id"], "nombre": c["nombre"],
                          "especialidades": c.get("especialidades"),
                          "capacidades": [x["id"] for x in self.capacidades_de(c["id"])],
                          "memoria": len((self._memoria(c["id"]).get("lecciones") or []))}
                         for c in colonias],
            "herramientas": [{"id": h["id"], "nombre": h["nombre"], "tipo": h["tipo"],
                              "version": h.get("version"), "hash": h.get("hash"),
                              "dependencias": h.get("dependencias"),
                              "procedencia": h.get("procedencia"),
                              "descendencia": h.get("descendencia"),
                              "pruebas": len(h.get("pruebas") or [])}
                             for h in herramientas],
            "transferencias": [e for e in eventos if e["tipo"] in
                               ("capacidad_instalada", "transferencia", "composicion")],
            "eventos": eventos[-80:],
            "totales": {"colonias": len(colonias), "herramientas": len(herramientas),
                        "eventos": len(eventos)},
        }
