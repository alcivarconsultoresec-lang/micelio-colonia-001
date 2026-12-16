"""MICELIO v5 — colonia con capacidades, cognición externa y economía.

Ciclo de vida implementado por generación:

1. **Evaluar** cada espora en el banco de 12 tareas (dev), según las capacidades
   que posee; cada capacidad tiene coste, así que más no siempre es mejor.
2. **Economía**: un presupuesto finito paga evaluaciones, capacidades y hijas.
   Cuando escasea, la reproducción se limita (no es decorativo: se consume).
3. **Selección** por eficiencia (puntuación / coste) con elitismo.
4. **Herencia vertical**: las hijas heredan capacidades y genoma mutado.
5. **Transferencia horizontal**: se mide la utilidad de una capacidad en holdout
   y solo se propaga si supera el umbral; si no, se registra la negativa.
6. **Cognición externa** (opcional): si hay presupuesto y proveedor disponible,
   la colonia consulta un modelo gratuito para resolver el banco de tareas
   reales; si la respuesta **verificada** supera al solucionador local, nace una
   capacidad externa y se concede a una espora. La llamada y el modelo quedan
   registrados.
7. **Checkpoint** por generación y reanudación desde el estado guardado.

Uso::

    python -m micelio.v5 --generaciones 8 --poblacion 12 --minutos 2
    python -m micelio.v5 --reanudar
"""

import argparse
import json
import os
import time
import traceback

from . import banco, capacidades, proposito, real_tasks
from .evaluator import SporeEvaluator  # noqa: F401  (compatibilidad de import)
from .persistence import atomic_write_json, read_json
from .resources import ResourcePool

BASE = ".runs/v5"
GANANCIA_MINIMA_EXTERNA = 0.10
EXITOS_MINIMOS_EXTERNOS = 0.60
CONSULTAS_MAX = 30


# --------------------------------------------------------------------------
# Esporas
# --------------------------------------------------------------------------
def _nueva_espora(rng, indice, catalogo):
    estrategia = {
        "temperatura": round(rng.uniform(0.1, 1.1), 3),
        "exploracion": round(rng.uniform(0.05, 0.9), 3),
        "tasa_mutacion": round(rng.uniform(0.02, 0.45), 3),
    }
    elegidas = rng.sample(sorted(catalogo), 2)
    return {
        "id": "e_%06x" % rng.getrandbits(24),
        "generacion": 1,
        "linaje": "root",
        "genoma": {"id": "g_%06x" % rng.getrandbits(24), "estrategia": estrategia},
        "capacidades": list(elegidas),
        "procedencia": {cap: "inicial" for cap in elegidas},
        "recursos": 0.0,
    }


def _mutar(genoma, rng, tasa):
    estrategia = dict(genoma["estrategia"])
    for clave, delta, bajo, alto in (
        ("temperatura", 0.15, 0.05, 1.2),
        ("exploracion", 0.12, 0.02, 0.95),
        ("tasa_mutacion", 0.05, 0.01, 0.5),
    ):
        if rng.random() < tasa:
            estrategia[clave] = round(max(bajo, min(alto, estrategia[clave] + rng.uniform(-delta, delta))), 3)
    return {"id": "g_%06x" % rng.getrandbits(24), "estrategia": estrategia}


# --------------------------------------------------------------------------
# Cognición externa
# --------------------------------------------------------------------------
def _solucionador_local(bateria):
    """Respuesta sin inteligencia externa: deliberadamente mediocre.

    Sirve de línea base contra la que se mide si la capacidad externa aporta.
    No es un modelo: es la ausencia de la capacidad, y puntúa bajo por diseño.
    """
    respuesta = {
        "aritmetica": [0 for _ in bateria["aritmetica"]],
        "extraccion": [],
        "clasificacion": ["NORMAL" for _ in bateria["clasificacion"]],
    }
    return json.dumps(respuesta)


def consultar_externo(estado, max_consultas=CONSULTAS_MAX):
    """Consulta un modelo gratuito y devuelve la capacidad si supera al local."""
    usadas = int(estado.get("consultas_usadas", 0))
    if usadas >= max_consultas:
        return {"ok": False, "motivo": "presupuesto de consultas agotado", "usadas": usadas}

    bateria, prompt = real_tasks.build_battery(seed=7)
    local = real_tasks.grade(bateria, _solucionador_local(bateria))
    estado["consultas_usadas"] = usadas + 1

    try:
        from . import externo

        # La colonia usa el mismo enrutador que las misiones del hábitat:
        # DeepSeek -> OpenRouter -> Gemini. El modelo externo es un recurso
        # del ciclo evolutivo, no una integración aislada con un proveedor.
        resultado = externo._consultar(
            prompt, max_tokens=700, temperature=0.2, attempts_limit=4)
    except Exception as error:  # proveedor caído: no se inventa capacidad
        estado.setdefault("consultas", []).append({
            "cuando": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "ok": False, "error": str(error)[:300], "local": local["score"],
        })
        return {"ok": False, "motivo": str(error)[:300], "local": local["score"], "usadas": estado["consultas_usadas"]}

    externo = real_tasks.grade(bateria, resultado["texto"])
    ganancia = round(externo["score"] - local["score"], 6)
    registro = {
        "cuando": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "ok": True,
        "modelo": resultado.get("modelo"),
        "proveedor": resultado.get("proveedor"),
        "provider_attempts": resultado.get("provider_attempts") or [],
        "model_attempts": resultado.get("attempts") or [],
        "latencia_ms": resultado.get("latencia_ms"),
        "local": local["score"],
        "externo": externo["score"],
        "ganancia": ganancia,
        "tokens": resultado.get("usage"),
        "fallos_previos": len(resultado.get("attempts") or []),
    }
    estado.setdefault("consultas", []).append(registro)

    if externo["score"] >= EXITOS_MINIMOS_EXTERNOS and ganancia >= GANANCIA_MINIMA_EXTERNA:
        capacidad = capacidades.CapacidadExterna(
            tarea="razonamiento_externo",
            modelo=resultado.get("modelo") or "desconocido",
            score=externo["score"],
            latencia_ms=resultado.get("latencia_ms"))
        return {"ok": True, "capacidad": capacidad, "registro": registro}
    return {"ok": False, "motivo": "no supera al solucionador local", "registro": registro}


# --------------------------------------------------------------------------
# Evaluación de la colonia
# --------------------------------------------------------------------------
def _puntuar(espora, catalogo, salt, tareas):
    tareas_espora = [t for t in tareas if t in espora["capacidades"]]
    if not tareas_espora:
        return 0.0, {}
    resultado = banco.evaluar(espora["genoma"], espora["capacidades"], salt, tareas_espora)
    return resultado["score"], resultado["tareas"]


def _coste(espora, catalogo):
    return sum(catalogo[cap].coste for cap in espora["capacidades"] if cap in catalogo)


def _paso(estado, rng, catalogo, pool, config):
    generacion = int(estado["generacion"]) + 1
    estado["generacion"] = generacion
    poblacion = estado["poblacion"]
    tareas = list(config["tareas"])

    pool.regenerate()
    disponibles = float(pool.available())

    for espora in poblacion:
        score, detalle = _puntuar(espora, catalogo, banco.SALT_DEV, tareas)
        score_holdout, _ = _puntuar(espora, catalogo, banco.SALT_HOLDOUT, tareas)
        coste = _coste(espora, catalogo)
        espora["score_dev"] = round(score, 6)
        espora["score_holdout"] = round(score_holdout, 6)
        espora["brecha"] = round(score - score_holdout, 6)
        if config.get("seleccion") == "mixta":
            # Selección consciente de la generalización: la mitad del mérito viene
            # de lo que rinde cuando el objetivo se desplaza (holdout).
            base_merito = 0.5 * score + 0.5 * score_holdout
        else:
            base_merito = score
        espora["eficiencia"] = round(base_merito / coste, 6) if coste else 0.0
        espora["detalle_dev"] = detalle
        if disponibles >= coste:
            try:
                pool.consume(coste, note="evaluacion:%s" % espora["id"])
                disponibles = float(pool.available())
                espora["recursos"] = round(espora.get("recursos", 0.0) + coste, 4)
            except Exception:
                pass

    poblacion.sort(key=lambda e: (e["eficiencia"], e["score_dev"]), reverse=True)
    mejor = poblacion[0]
    media = sum(e["score_dev"] for e in poblacion) / len(poblacion)

    # --- transferencia horizontal con control de utilidad
    transferencias = []
    if len(poblacion) >= 3:
        donante = poblacion[0]
        candidatas = [cap for cap in donante["capacidades"] if cap in catalogo]
        if candidatas:
            cap_id = rng.choice(sorted(candidatas))
            capacidad = catalogo[cap_id]
            poseedores = [e for e in poblacion if cap_id in e["capacidades"]]
            resto = [e for e in poblacion if cap_id not in e["capacidades"]]
            decision = capacidades.decidir_propagacion(capacidad, poseedores, resto)
            decision["donante"] = donante["id"]
            if decision["propagar"] and resto:
                receptor = rng.choice(resto)
                receptor["capacidades"] = sorted(set(receptor["capacidades"]) | {cap_id})
                receptor["procedencia"][cap_id] = "transferencia:%s" % donante["id"]
                decision["receptor"] = receptor["id"]
                capacidad.anotar("transferencia horizontal", "de %s a %s" % (donante["id"], receptor["id"]))
            transferencias.append(decision)

    # --- reproducción con presupuesto
    cupo = 0
    try:
        cupo = int(pool.children_affordable(max(1, len(poblacion) // 2)))
    except Exception:
        cupo = max(1, len(poblacion) // 2)
    nuevas = []
    for _ in range(max(0, min(cupo, len(poblacion) // 2))):
        padre = rng.choice(poblacion[: max(2, len(poblacion) // 2)])
        hija = {
            "id": "e_%06x" % rng.getrandbits(24),
            "generacion": generacion,
            "linaje": padre["id"],
            "genoma": _mutar(padre["genoma"], rng, config["mutacion"]),
            "capacidades": list(padre["capacidades"]),
            "procedencia": dict(padre["procedencia"]),
            "recursos": 0.0,
        }
        # herencia vertical: a veces pierde una capacidad (coste) y gana otra
        if len(hija["capacidades"]) > 2 and rng.random() < 0.25:
            quitada = rng.choice(sorted(hija["capacidades"]))
            hija["capacidades"].remove(quitada)
            hija["procedencia"].pop(quitada, None)
        if rng.random() < 0.35:
            nueva_cap = rng.choice(sorted(catalogo))
            if nueva_cap not in hija["capacidades"]:
                hija["capacidades"] = sorted(set(hija["capacidades"]) | {nueva_cap})
                hija["procedencia"][nueva_cap] = "vertical:%s" % padre["id"]
        try:
            pool.consume(pool.child_cost, note="reproduccion")
        except Exception:
            pass
        nuevas.append(hija)

    poblacion = poblacion[: max(2, len(poblacion) - len(nuevas))] + nuevas
    estado["poblacion"] = poblacion

    # --- cognición externa (una vez por sesión, con presupuesto)
    adquisicion = None
    if config["consultar"] and "razonamiento_externo" not in catalogo:
        resultado = consultar_externo(estado, config["consultas_max"])
        if resultado.get("ok"):
            capacidad = resultado["capacidad"]
            catalogo[capacidad.tarea] = capacidad
            mejor["capacidades"] = sorted(set(mejor["capacidades"]) | {capacidad.tarea})
            mejor["procedencia"][capacidad.tarea] = "externa:%s" % (capacidad.modelo or "modelo")
            adquisicion = {"capacidad": capacidad.id, "modelo": capacidad.modelo,
                           "score": capacidad.score_verificacion,
                           "registro": resultado.get("registro")}
        else:
            adquisicion = {"ok": False, "motivo": resultado.get("motivo"),
                           "registro": resultado.get("registro")}

    # --- holdout del mejor
    score_holdout, detalle_holdout = _puntuar(mejor, catalogo, banco.SALT_HOLDOUT, tareas)

    registro = {
        "generacion": generacion,
        "best_dev": mejor["score_dev"],
        "best_holdout": round(score_holdout, 6),
        "brecha_generalizacion": round(mejor["score_dev"] - score_holdout, 6),
        "media_dev": round(media, 6),
        "mejor": mejor["id"],
        "capacidades": sorted(mejor["capacidades"]),
        "diversidad_capacidades": len({cap for e in poblacion for cap in e["capacidades"]}),
        "transferencias": transferencias,
        "adquisicion_externa": adquisicion,
        "consultas_usadas": estado.get("consultas_usadas", 0),
        "recursos_disponibles": round(disponibles, 2),
        "cupo_reproduccion": cupo,
        "poblacion": len(poblacion),
        "economia": pool.summary(),
        "deriva": proposito.detectar_deriva(estado["historia"])["total"],
    }
    estado["historia"].append(registro)
    return registro


def _estado_inicial(config, rng, catalogo):
    poblacion = [_nueva_espora(rng, i, catalogo) for i in range(config["poblacion"])]
    return {
        "version": "5.0",
        "creado": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "generacion": 0,
        "poblacion": poblacion,
        "historia": [],
        "consultas_usadas": 0,
        "consultas": [],
        "proposito": proposito.inyectar("."),
        "config": {k: v for k, v in config.items() if k != "catalogo"},
    }


def ejecutar(config, base=BASE):
    os.makedirs(base, exist_ok=True)
    ruta_estado = os.path.join(base, "estado.json")
    rng = seed_rng(config["seed"])
    catalogo = capacidades.catalogo_local()

    if config["reanudar"] and os.path.exists(ruta_estado):
        estado = read_json(ruta_estado, {}) or {}
        print("Reanudando desde generación %s" % estado.get("generacion"), flush=True)
        verificacion = proposito.verificar(estado, ".")
        if not verificacion.get("ok"):
            print("Reinyectando propósito: %s" % verificacion.get("motivo"), flush=True)
            estado["proposito"] = proposito.inyectar(".")
        # Reconstruye los objetos Capacidad externas registradas.
        for consulta in estado.get("consultas", []):
            if consulta.get("ok") and "clasificacion" not in catalogo:
                catalogo["clasificacion"] = capacidades.CapacidadExterna(
                    "clasificacion", consulta.get("modelo") or "reanudada",
                    consulta.get("externo", 0.0), consulta.get("latencia_ms"))
    else:
        estado = _estado_inicial(config, rng, catalogo)

    memoria_dir = os.path.join(base, "memory")
    os.makedirs(memoria_dir, exist_ok=True)
    pool = ResourcePool(memoria_dir, capacity=140.0, regen=45.0, child_cost=7.0)

    inicio = time.time()
    presupuesto_s = config["minutos"] * 60.0
    try:
        while (estado["generacion"] < config["generaciones"]
               and time.time() - inicio < presupuesto_s):
            registro = _paso(estado, rng, catalogo, pool, config)
            print("gen %2d · dev %.4f · holdout %.4f · caps %d · transfer %d · consultas %d" % (
                registro["generacion"], registro["best_dev"], registro["best_holdout"],
                len(registro["capacidades"]), len([t for t in registro["transferencias"] if t.get("propagar")]),
                registro["consultas_usadas"]), flush=True)
            estado["actualizado"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            atomic_write_json(ruta_estado, estado)
    except KeyboardInterrupt:
        estado["cierre"] = {"motivo": "interrupcion", "cuando": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        atomic_write_json(ruta_estado, estado)
        print("Cierre seguro: estado guardado.", flush=True)
    except Exception:
        estado["cierre"] = {"motivo": "error", "detalle": traceback.format_exc()[-800:],
                            "cuando": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        atomic_write_json(ruta_estado, estado)
        raise

    mejor = max(estado["poblacion"], key=lambda e: e.get("eficiencia", 0.0))
    resumen = {
        "estado_json": ruta_estado,
        "generaciones": estado["generacion"],
        "poblacion": len(estado["poblacion"]),
        "consultas_usadas": estado.get("consultas_usadas", 0),
        "mejor_espora": mejor["id"],
        "mejor_capacidades": sorted(mejor["capacidades"]),
        "historia": [{k: v for k, v in r.items() if k in (
            "generacion", "best_dev", "best_holdout", "media_dev",
            "diversidad_capacidades", "consultas_usadas", "recursos_disponibles")}
            for r in estado["historia"]],
        "deriva": proposito.detectar_deriva(estado["historia"])["alertas"],
        "plan": proposito.seleccionar_siguiente(proposito.detectar_deriva(estado["historia"])["alertas"]),
        "duracion_s": round(time.time() - inicio, 2),
    }
    atomic_write_json(os.path.join(base, "resumen.json"), resumen)
    return resumen


def seed_rng(seed):
    import random
    return random.Random(int(seed))


def main(argv=None):
    parser = argparse.ArgumentParser(description="MICELIO v5 — colonia con capacidades y cognición")
    parser.add_argument("--generaciones", type=int, default=8)
    parser.add_argument("--poblacion", type=int, default=12)
    parser.add_argument("--minutos", type=float, default=2.0)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--reanudar", action="store_true")
    parser.add_argument("--consultar", action="store_true", help="permite consultas externas (requiere red autorizada)")
    parser.add_argument("--consultas-max", type=int, default=CONSULTAS_MAX)
    parser.add_argument("--tareas", default="")
    parser.add_argument("--mutacion", type=float, default=0.2)
    parser.add_argument("--seleccion", choices=["dev", "mixta"], default="dev")
    parser.add_argument("--base", default=BASE)
    args = parser.parse_args(argv)

    tareas = [t for t in args.tareas.split(",") if t] or banco.ids()
    config = {
        "generaciones": args.generaciones,
        "poblacion": args.poblacion,
        "minutos": args.minutos,
        "seed": args.seed,
        "reanudar": args.reanudar,
        "consultar": args.consultar,
        "consultas_max": args.consultas_max,
        "tareas": tareas,
        "mutacion": args.mutacion,
        "seleccion": args.seleccion,
    }
    print("seleccion:", args.seleccion, flush=True)
    resumen = ejecutar(config, base=args.base)
    print(json.dumps(resumen, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
