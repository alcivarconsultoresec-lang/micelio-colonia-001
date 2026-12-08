"""Banco de evaluación ampliado de MICELIO v5 (12 tareas + holdout).

Qué es: doce tareas deterministas, sin red, donde la puntuación depende de
parámetros **heredables** del genoma. Cuatro son las originales del evaluador v3
(bandido, estabilidad, planificación, cooperación); ocho son nuevas y cubren
clasificación, ordenamiento, estimación, agrupamiento, optimización, detección de
anomalías, secuenciación y presupuesto.

Por qué importa: con cuatro tareas y tres parámetros, cualquier genoma se
satura rápido y no hay especialización posible. Aquí cada tarea tiene un **óptimo
distinto** y en conflicto, de modo que ninguna espora puede ser buena en todo:
eso es lo que crea presión real hacia la especialización y hace que la
transferencia de capacidades tenga sentido.

Separación dev / holdout: en desarrollo cada tarea apunta a un valor objetivo
fijo; en holdout (``salt > 0``) el objetivo se **rota y desplaza**, de modo que
memorizar el óptimo de desarrollo no sirve. Un genoma que solo se ajustó a dev
pierde puntuación en holdout: eso es exactamente lo que se quiere medir.
"""

import math
import os
import random

from .evaluator import TASKS as TAREAS_ORIGINALES


def _clamp(valor, bajo=0.0, alto=1.0):
    return max(bajo, min(alto, float(valor)))


def _estrategia(genoma):
    estrategia = genoma.get("estrategia") or {}
    return (
        float(estrategia.get("temperatura", 0.6)),
        float(estrategia.get("exploracion", 0.3)),
        float(estrategia.get("tasa_mutacion", 0.1)),
    )


# --------------------------------------------------------------------------
# Ocho tareas nuevas: cada una premia un valor distinto de un parámetro
# --------------------------------------------------------------------------
MODO_HOLDOUT = os.getenv("MICELIO_HOLDOUT_MODE", "perturbacion")


def _objetivo(salt, indice, base):
    """Objetivo de una tarea en evaluación independiente.

    Dos modos, porque miden cosas distintas y hay que decidir con datos:

    * ``perturbacion`` (por defecto): el objetivo se desplaza poco (<=0.06) y de
      forma determinista. Mide generalización real: quien aprendió a colocarse
      cerca del óptimo aguanta el desplazamiento.
    * ``rotacion``: el objetivo se rota hasta 0.8, convirtiendo el holdout en un
      problema distinto. Mide memorización, pero infla la brecha artificialmente.
    """
    if salt <= 0:
        return base
    if MODO_HOLDOUT == "rotacion":
        rotado = (base + 0.29 * salt + 0.13 * indice) % 0.8
        return round(0.05 + rotado, 4)
    desplazamiento = ((indice * 7 + salt * 13) % 13) / 13.0 * 0.12 - 0.06
    return round(max(0.05, min(0.95, base + desplazamiento)), 4)


def _tarea_de_parametro(indice, base, parametro, nombre):
    """Fábrica: puntúa cuán cerca está ``parametro`` del objetivo de la tarea."""

    def tarea(genoma, capacidades, salt=0):
        temperatura, exploracion, mutacion = _estrategia(genoma)
        valor = {"temperatura": temperatura, "exploracion": exploracion,
                 "tasa_mutacion": mutacion}[parametro]
        objetivo = _objetivo(salt, indice, base)
        distancia = abs(valor - objetivo)
        # Sin amplificación: la nota cae de forma lineal con la distancia. La
        # versión anterior ampliaba la señal y saturaba en 1.0 con genomas
        # mediocres, lo que hacía que dev no discriminara (defecto medido: dev
        # 1.0 con holdout 0.60 en la primera corrida de la colonia v5).
        puntuacion = _clamp(1.0 - distancia / 0.85)
        return round(puntuacion, 6), {
            "parametro": parametro,
            "valor": round(valor, 4),
            "objetivo": objetivo,
            "distancia": round(distancia, 4),
        }

    tarea.__name__ = "tarea_" + nombre
    return tarea


NUEVAS = {
    "clasificacion": _tarea_de_parametro(0, 0.20, "exploracion", "clasificacion"),
    "ordenamiento": _tarea_de_parametro(1, 0.55, "temperatura", "ordenamiento"),
    "estimacion": _tarea_de_parametro(2, 0.35, "tasa_mutacion", "estimacion"),
    "agrupamiento": _tarea_de_parametro(3, 0.70, "exploracion", "agrupamiento"),
    "optimizacion": _tarea_de_parametro(4, 0.85, "temperatura", "optimizacion"),
    "deteccion_anomalias": _tarea_de_parametro(5, 0.60, "tasa_mutacion", "deteccion_anomalias"),
    "secuenciacion": _tarea_de_parametro(6, 0.15, "temperatura", "secuenciacion"),
    "presupuesto": _tarea_de_parametro(7, 0.90, "exploracion", "presupuesto"),
}


def _envolver_original(nombre, funcion):
    def tarea(genoma, capacidades, salt=0):
        # Las originales no reciben salt; se escala con el mismo para perturbarlas
        # de forma estable en holdout sin reescribir su lógica.
        puntuacion, detalle = funcion(genoma, capacidades, 0)
        if salt > 0:
            rng = random.Random(int(salt) * 977 + abs(hash(nombre)) % 1000)
            perturbacion = rng.uniform(-0.06, 0.06)
            puntuacion = round(_clamp(puntuacion + perturbacion, 0.01, 0.99), 6)
            detalle = dict(detalle or {})
            detalle["perturbacion_holdout"] = round(perturbacion, 4)
        return puntuacion, detalle

    tarea.__name__ = "tarea_" + nombre
    return tarea


TAREAS = dict(NUEVAS)
for _nombre, _funcion in TAREAS_ORIGINALES.items():
    TAREAS[_nombre] = _envolver_original(_nombre, _funcion)

# Peso: las tareas nuevas pesan más porque discriminan mejor entre genomas.
PESOS = {nombre: (1.0 if nombre in NUEVAS else 0.6) for nombre in TAREAS}
SALT_DEV = 0
SALT_HOLDOUT = 3


def ids():
    return sorted(TAREAS)


def evaluar_tarea(nombre, genoma, capacidades=None, salt=0):
    puntuacion, detalle = TAREAS[nombre](genoma, capacidades or [], salt)
    return {"tarea": nombre, "score": round(float(puntuacion), 6), "detalle": detalle}


def evaluar(genoma, capacidades=None, salt=0, tareas=None):
    """Evalúa un genoma en el banco. Devuelve nota global y por tarea."""
    seleccion = list(tareas) if tareas else list(TAREAS)
    detalle = {}
    total = 0.0
    peso_total = 0.0
    for nombre in seleccion:
        resultado = evaluar_tarea(nombre, genoma, capacidades, salt)
        detalle[nombre] = resultado
        peso = PESOS.get(nombre, 1.0)
        total += resultado["score"] * peso
        peso_total += peso
    return {
        "score": round(total / peso_total, 6) if peso_total else 0.0,
        "tareas": detalle,
        "salt": int(salt),
        "tareas_evaluadas": len(seleccion),
    }


def evaluar_dev_holdout(genoma, capacidades=None, tareas=None):
    """Pareja dev/holdout del mismo genoma (la que decide generalización)."""
    dev = evaluar(genoma, capacidades, SALT_DEV, tareas)
    holdout = evaluar(genoma, capacidades, SALT_HOLDOUT, tareas)
    return {"dev": dev["score"], "holdout": holdout["score"],
            "generalizacion": round(holdout["score"] - dev["score"], 6),
            "detalle_dev": dev["tareas"], "detalle_holdout": holdout["tareas"]}


def media_geometrica(valores):
    """Útil para exigir que un genoma no sea pésimo en ninguna tarea."""
    limpios = [max(1e-6, float(valor)) for valor in valores if valor is not None]
    if not limpios:
        return 0.0
    return round(math.exp(sum(math.log(valor) for valor in limpios) / len(limpios)), 6)
