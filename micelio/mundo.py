"""Mundo abierto de MICELIO (v7).

Salto cualitativo: hasta ahora el banco tenía 12 tareas fijas y los espacios solo
las recombinaban. Eso acaba siempre en un techo: el organismo se adapta a un
mundo que no cambia.

Aquí el **mundo evoluciona**. Cada tarea es una especificación (parámetro,
objetivo, tolerancia) y puede:

* **mutar**: su objetivo se desplaza y su tolerancia cambia;
* **complicarse**: pasa de exigir un parámetro a exigir dos a la vez;
* **multiplicarse**: aparece una tarea nueva derivada de una existente.

Así el espacio de desafíos no se agota. La novedad se mide: cuántas tareas
distintas existen, cuántas se crearon y cuánto tarda la colonia en recuperar
aptitud después de cada novedad.

Todo es determinista y sin red.
"""

import random

VERSION = "7.0"
PARAMETROS = ("temperatura", "exploracion", "tasa_mutacion")
MAX_TAREAS = 400


def _clamp(valor, bajo=0.01, alto=0.99):
    return max(bajo, min(alto, float(valor)))


def _estrategia(genoma):
    estrategia = genoma.get("estrategia") or {}
    return (
        float(estrategia.get("temperatura", 0.6)),
        float(estrategia.get("exploracion", 0.3)),
        float(estrategia.get("tasa_mutacion", 0.1)),
    )


def _valor(parametro, genoma):
    temperatura, exploracion, mutacion = _estrategia(genoma)
    return {"temperatura": temperatura, "exploracion": exploracion,
            "tasa_mutacion": mutacion}.get(parametro, 0.5)


def inicial():
    """Doce tareas iniciales: los desafíos con los que nace MICELIO."""
    base = [
        ("clasificacion", "exploracion", 0.20, 0.85),
        ("ordenamiento", "temperatura", 0.55, 0.85),
        ("estimacion", "tasa_mutacion", 0.35, 0.85),
        ("agrupamiento", "exploracion", 0.70, 0.85),
        ("optimizacion", "temperatura", 0.85, 0.85),
        ("deteccion_anomalias", "tasa_mutacion", 0.60, 0.85),
        ("secuenciacion", "temperatura", 0.15, 0.85),
        ("presupuesto", "exploracion", 0.90, 0.85),
        ("bandido", "exploracion", 0.30, 0.85),
        ("estabilidad", "temperatura", 0.60, 0.85),
        ("planificacion", "exploracion", 0.50, 0.85),
        ("cooperacion", "temperatura", 0.40, 0.85),
    ]
    return [
        {"id": nombre, "tipo": "simple", "parametro": parametro,
         "objetivo": objetivo, "tolerancia": tolerancia, "creada_en": 0, "origen": "inicial"}
        for nombre, parametro, objetivo, tolerancia in base
    ]


def _desplazamiento(salt):
    """Holdout: el objetivo se corre un poco para medir generalización."""
    return 0.0 if salt <= 0 else 0.04 * (1 + salt % 3)


def puntuar(tarea, genoma, salt=0):
    """Puntúa un genoma en una tarea del mundo. Devuelve 0..1."""
    objetivo = float(tarea.get("objetivo", 0.5)) + _desplazamiento(salt)
    objetivo = _clamp(objetivo)
    tolerancia = max(0.05, float(tarea.get("tolerancia", 0.85)))
    if tarea.get("tipo") == "doble":
        primero = abs(_valor(tarea["parametro"], genoma) - objetivo)
        segundo = abs(_valor(tarea.get("parametro2", "temperatura"), genoma)
                      - _clamp(float(tarea.get("objetivo2", 0.5)) + _desplazamiento(salt)))
        distancia = (primero + segundo) / 2.0
    else:
        distancia = abs(_valor(tarea["parametro"], genoma) - objetivo)
    return round(_clamp(1.0 - distancia / tolerancia), 6)


def _nuevo_id(mundo):
    existentes = {t["id"] for t in mundo}
    indice = 1
    while "tarea_%03d" % indice in existentes:
        indice += 1
    return "tarea_%03d" % indice


def mutar(mundo, rng, generacion, cantidad=1):
    """Crea tareas nuevas derivadas de las existentes. Devuelve las creadas."""
    creadas = []
    if len(mundo) >= MAX_TAREAS or not mundo:
        return creadas
    for _ in range(cantidad):
        padre = rng.choice(mundo)
        tipo = "doble" if rng.random() < 0.35 else "simple"
        hija = {
            "id": _nuevo_id(mundo),
            "tipo": tipo,
            "parametro": padre.get("parametro", "exploracion"),
            "objetivo": _clamp(float(padre.get("objetivo", 0.5)) + rng.uniform(-0.18, 0.18)),
            "tolerancia": round(max(0.25, float(padre.get("tolerancia", 0.85)) - rng.uniform(0.0, 0.20)), 3),
            "creada_en": generacion,
            "origen": "mutacion de %s" % padre["id"],
        }
        if tipo == "doble":
            hija["parametro2"] = rng.choice([p for p in PARAMETROS if p != hija["parametro"]])
            hija["objetivo2"] = round(rng.uniform(0.1, 0.9), 3)
        mundo.append(hija)
        creadas.append(hija)
    return creadas


def indice(mundo):
    return {t["id"]: t for t in mundo}


def puntuar_espacio(genoma, tareas, mundo_indice, salt=0):
    """Media del genoma en las tareas de un espacio (solo las que existen)."""
    validas = [mundo_indice[t] for t in tareas if t in mundo_indice]
    if not validas:
        return 0.0
    return round(sum(puntuar(t, genoma, salt) for t in validas) / len(validas), 6)
