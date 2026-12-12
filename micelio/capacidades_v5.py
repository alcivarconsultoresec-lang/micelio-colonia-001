"""Capacidades ejecutables, heredables y versionadas (MICELIO v5).

Una capacidad **no es un prompt**. Es un objeto con:

* ``id`` y ``version`` — identidad estable y versionado;
* ``interfaz`` — una función ejecutable sobre una tarea concreta;
* ``condiciones`` — umbral mínimo y coste de uso;
* ``evaluar`` — devuelve una puntuación verificable;
* ``procedencia`` — quién la originó (herencia, transferencia o consulta externa),
  cuándo y con qué evidencia.

Regla antiproliferación: antes de propagar una capacidad se mide su **utilidad**
como la ganancia media en holdout de quien la posee frente a quien no. Si no
supera el umbral, no se transmite y queda registrada la negativa.
"""

import hashlib
import time

from . import banco

UMBRAL_UTILIDAD = 0.01
COSTE_BASE = {"local": 1.0, "externa": 3.0}


def _ahora():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


class Capacidad:
    """Capacidad ejecutable sobre una tarea del banco."""

    def __init__(self, tarea, version="1.0", origen="local", umbral_uso=0.0,
                 coste=None, descripcion=""):
        self.id = "cap:" + tarea
        self.tarea = tarea
        self.version = version
        self.origen = origen  # local | herencia | transferencia | externa
        self.umbral_uso = float(umbral_uso)
        self.coste = COSTE_BASE.get(origen, 1.0) if coste is None else float(coste)
        self.descripcion = descripcion or "ejecuta la tarea %s del banco" % tarea
        self.creada = _ahora()
        self.procedencia = []

    # -------------------------------------------------------------- interfaz
    def ejecutar(self, genoma, salt=0):
        """Ejecuta la capacidad y devuelve el resultado con su procedencia."""
        resultado = banco.evaluar_tarea(self.tarea, genoma, [], salt)
        return {
            "capacidad": self.id,
            "version": self.version,
            "tarea": self.tarea,
            "score": resultado["score"],
            "detalle": resultado["detalle"],
            "coste": self.coste,
            "salt": int(salt),
            "procedencia": {
                "origen": self.origen,
                "creada": self.creada,
                "historial": list(self.procedencia)[-5:],
            },
        }

    def anotar(self, motivo, detalle=""):
        self.procedencia.append({"cuando": _ahora(), "motivo": motivo, "detalle": detalle})

    def ficha(self):
        return {
            "id": self.id,
            "tarea": self.tarea,
            "version": self.version,
            "origen": self.origen,
            "coste": self.coste,
            "umbral_uso": self.umbral_uso,
            "descripcion": self.descripcion,
            "creada": self.creada,
            "hash": hashlib.sha256(("%s|%s" % (self.id, self.version)).encode("utf-8")).hexdigest()[:12],
        }


class _OriginalCapacidad(Capacidad):
    """Capacidad local (sin IA) creada a partir de una tarea del banco."""

    def __init__(self, tarea):
        super().__init__(tarea, version="1.0", origen="local", coste=1.0)


class CapacidadExterna(Capacidad):
    """Capacidad nacida de una consulta a inteligencia externa y verificada.

    Solo se crea si la respuesta del modelo superó el umbral en el grader local;
    guarda modelo, latencia y puntuación como procedencia.
    """

    def __init__(self, tarea, modelo, score, latencia_ms=None):
        super().__init__(tarea, version="1.0-ext", origen="externa",
                         coste=COSTE_BASE["externa"],
                         descripcion="capacidad verificada por modelo externo en %s" % tarea)
        self.modelo = modelo
        self.score_verificacion = round(float(score), 6)
        self.latencia_ms = latencia_ms
        self.anotar("creada por consulta externa verificada",
                    "modelo=%s score=%.4f" % (modelo, self.score_verificacion))


def catalogo_local():
    """Todas las capacidades locales que el sistema puede adquirir."""
    return {tarea: _OriginalCapacidad(tarea) for tarea in banco.ids()}


def utilidad(capacidad, poseedores, no_poseedores, salt=None):
    """Ganancia media en holdout de quienes tienen la capacidad frente al resto.

    Es la regla que impide propagar capacidades inútiles o perjudiciales.
    """
    salt = banco.SALT_HOLDOUT if salt is None else int(salt)
    if not poseedores:
        return {"utilidad": 0.0, "motivo": "sin poseedores"}

    def media(spores):
        if not spores:
            return None
        valores = []
        for spore in spores:
            resultado = banco.evaluar_tarea(capacidad.tarea, spore["genoma"],
                                           spore.get("capacidades_ids") or [], salt)
            valores.append(resultado["score"])
        return sum(valores) / len(valores)

    con = media(poseedores)
    if no_poseedores:
        sin = media(no_poseedores)
        ganancia = round(float(con) - float(sin), 6)
        motivo = "comparado con no poseedores (n=%d)" % len(no_poseedores)
    else:
        # Sin grupo de control se usa la expectativa del propio genoma fuera de la
        # capacidad: la ganancia es el exceso sobre 0.5, no una comparación.
        ganancia = round(float(con) - 0.5, 6)
        motivo = "sin grupo de control; exceso sobre 0.5"
    return {
        "utilidad": ganancia,
        "media_poseedores": round(float(con), 6),
        "media_no_poseedores": round(float(sin), 6) if no_poseedores else None,
        "supera_umbral": ganancia >= UMBRAL_UTILIDAD,
        "motivo": motivo,
        "salt": salt,
    }


def decidir_propagacion(capacidad, poseedores, no_poseedores):
    """Decisión explícita de propagar o no, con su registro."""
    informe = utilidad(capacidad, poseedores, no_poseedores)
    informe["propagar"] = bool(informe["supera_umbral"])
    informe["capacidad"] = capacidad.id
    if not informe["propagar"]:
        informe["motivo_rechazo"] = "utilidad %.4f < umbral %.3f" % (
            informe["utilidad"], UMBRAL_UTILIDAD)
    return informe
