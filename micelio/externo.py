"""Evaluación externa pre-registrada: ¿una capacidad nueva funciona en holdout?

El requisito 17 de la Directiva Ω no se puede cumplir con más simulación. Este
módulo hace la prueba que sí vale:

1. Genera **dos baterías independientes** de tareas reales (aritmética,
   extracción y clasificación) con semillas distintas: `dev` y `holdout`.
2. Resuelve ambas con el solucionador local determinista y las puntúa.
3. Consulta un **modelo gratuito real** (OpenRouter) con la batería de desarrollo
   y con la de holdout, y las puntúa con el mismo corrector.
4. Aplica un **margen pre-registrado** (`MARGEN_MEJORA`): la capacidad solo se
   declara demostrada si el holdout supera al local por ese margen.

No usa rutas de pago: `openrouter` filtra por precio 0. Si no hay clave o red,
no inventa resultado: termina con código 3 y lo dice.

Uso::

    OPENROUTER_API_KEY=... MICELIO_ALLOW_NETWORK=1 python -m micelio.externo --evaluar
"""

import argparse
import hashlib
import json
import os
import time

from . import real_tasks, v5

MARGEN_MEJORA = 0.002      # pre-registrado antes de ver resultados
SEMILLA_DEV = 7
SEMILLA_HOLDOUT = 3
MAX_TOKENS = 700
TEMPERATURA = 0.2
DIR_EXPERIMENTOS = os.path.join("experimentos", "externos")


def _digest(texto):
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()[:16]


def _puntuar(bateria, texto):
    return real_tasks.grade(bateria, texto)


def evaluar(salida=None):
    """Ejecuta la evaluación externa y devuelve el registro con veredicto."""
    bateria_dev, prompt_dev = real_tasks.build_battery(seed=SEMILLA_DEV)
    bateria_hold, prompt_hold = real_tasks.build_battery(seed=SEMILLA_HOLDOUT)

    local_dev = _puntuar(bateria_dev, v5._solucionador_local(bateria_dev))
    local_hold = _puntuar(bateria_hold, v5._solucionador_local(bateria_hold))

    from . import openrouter

    respuestas = {}
    for nombre, prompt in (("dev", prompt_dev), ("holdout", prompt_hold)):
        respuestas[nombre] = openrouter.chat_with_fallback(
            [{"role": "user", "content": prompt}],
            max_tokens=MAX_TOKENS,
            temperature=TEMPERATURA,
            attempts_limit=4,
        )

    externo_dev = _puntuar(bateria_dev, respuestas["dev"]["texto"])
    externo_hold = _puntuar(bateria_hold, respuestas["holdout"]["texto"])
    ganancia = round(externo_hold["score"] - local_hold["score"], 6)
    demostrada = ganancia >= MARGEN_MEJORA

    registro = {
        "id": "EXP-EXTERNO-%s" % time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()),
        "fecha": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "hipotesis": ("Una capacidad adquirida de un modelo real resuelve tareas que el "
                      "solucionador local no resuelve, y se sostiene en tareas no vistas (holdout)."),
        "diseno": {
            "bateria": "aritmetica + extraccion + clasificacion",
            "semilla_dev": SEMILLA_DEV,
            "semilla_holdout": SEMILLA_HOLDOUT,
            "items_por_bateria": (len(bateria_dev["aritmetica"]) + len(bateria_dev["extraccion"])
                                  + len(bateria_dev["clasificacion"])),
            "margen_pre_registrado": MARGEN_MEJORA,
            "digest_prompt_dev": _digest(prompt_dev),
            "digest_prompt_holdout": _digest(prompt_hold),
            "consultas": 2,
        },
        "resultados": {
            "local_dev": local_dev["score"],
            "externo_dev": externo_dev["score"],
            "local_holdout": local_hold["score"],
            "externo_holdout": externo_hold["score"],
            "ganancia_holdout": ganancia,
            "items_ok_externo_holdout": externo_hold["items_ok"],
            "items_total_holdout": externo_hold["items_total"],
            "modelo": respuestas["holdout"].get("modelo"),
            "latencia_ms": respuestas["holdout"].get("latencia_ms"),
            "tokens": respuestas["holdout"].get("usage"),
            "coste_usd": 0.0,
            "reintentos": len(respuestas["holdout"].get("attempts") or []),
        },
        "veredicto": "capacidad_nueva_demostrada" if demostrada else "no_demostrada",
        "decision": ("CONSERVAR: la capacidad externa supera al local en holdout con margen."
                     if demostrada else
                     "NO CONSERVAR: la ganancia en holdout no alcanza el margen pre-registrado."),
        "evidencia": ["resultado.json", "respuesta_dev.txt", "respuesta_holdout.txt"],
    }

    destino = salida or os.path.join(DIR_EXPERIMENTOS, registro["id"])
    os.makedirs(destino, exist_ok=True)
    with open(os.path.join(destino, "respuesta_dev.txt"), "w", encoding="utf-8") as handle:
        handle.write(respuestas["dev"]["texto"])
    with open(os.path.join(destino, "respuesta_holdout.txt"), "w", encoding="utf-8") as handle:
        handle.write(respuestas["holdout"]["texto"])
    with open(os.path.join(destino, "resultado.json"), "w", encoding="utf-8") as handle:
        json.dump(registro, handle, indent=2, ensure_ascii=False)

    print("externo: local_holdout=%.4f externo_holdout=%.4f ganancia=%+.4f veredicto=%s" % (
        local_hold["score"], externo_hold["score"], ganancia, registro["veredicto"]), flush=True)
    print("evidencia: %s" % destino, flush=True)
    return registro


def evidencia_disponible():
    """Lee la mejor evidencia externa ya registrada (para el medidor de misión)."""
    mejor = None
    if not os.path.isdir(DIR_EXPERIMENTOS):
        return None
    for nombre in sorted(os.listdir(DIR_EXPERIMENTOS)):
        ruta = os.path.join(DIR_EXPERIMENTOS, nombre, "resultado.json")
        try:
            with open(ruta, "r", encoding="utf-8") as handle:
                datos = json.load(handle)
        except (OSError, json.JSONDecodeError):
            continue
        if datos.get("veredicto") == "capacidad_nueva_demostrada":
            if mejor is None or (datos.get("fecha") or "") > (mejor.get("fecha") or ""):
                mejor = datos
    return mejor


def main(argv=None):
    parser = argparse.ArgumentParser(description="Evaluación externa pre-registrada")
    parser.add_argument("--evaluar", action="store_true", help="ejecuta la evaluación completa")
    parser.add_argument("--salida", default=None)
    args = parser.parse_args(argv)
    try:
        registro = evaluar(args.salida)
    except Exception as error:  # noqa: BLE001 - sin clave o sin red no hay resultado
        print("externo: no se pudo evaluar (%s)" % str(error)[:200], flush=True)
        return 3
    return 0 if registro["veredicto"] == "capacidad_nueva_demostrada" else 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
