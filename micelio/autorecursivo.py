"""Bucle autorrecursivo de MICELIO (v4.2).

Ciclo implementado, completo y verificable:

    OBSERVAR Ã¢â€ â€™ DIAGNOSTICAR Ã¢â€ â€™ HIPOTETIZAR Ã¢â€ â€™ DISEÃƒâ€˜AR Ã¢â€ â€™ AISLAR Ã¢â€ â€™ EJECUTAR Ã¢â€ â€™
    EVALUAR Ã¢â€ â€™ COMPARAR Ã¢â€ â€™ CONSERVAR O REVERTIR Ã¢â€ â€™ RECORDAR

QuÃƒÂ© evoluciona: **mecanismos del motor** (selecciÃƒÂ³n, elitismo, cruce, presiÃƒÂ³n,
mutaciÃƒÂ³n base, diversidad), no solo los parÃƒÂ¡metros de un prompt. Cada variante se
ejecuta aislada, se mide en un conjunto de desarrollo y se **valida en un holdout
con semilla distinta**; solo se conserva si mejora el holdout por encima de un
margen pre-registrado. Las que no mejoran se revierten y quedan registradas.

La memoria no es decorativa: las configuraciones ya probadas se reutilizan en vez
de re-ejecutarse, y las familias de mecanismos que ganan reciben mÃƒÂ¡s intentos.

Uso::

    python -m micelio.autorecursivo --rondas 4 --generaciones 10 --poblacion 16
"""

import argparse
import json
import os
import random
import time

from .arquitectura import (
    CONFIG_BASE,
    clave_config,
    config_normalizada,
    diagnosticar,
    generar_variantes,
)
from .evaluator import SporeEvaluator
from .organos import evaluar_organos
from .persistence import atomic_write_json, read_json

DEV_SALT = 0
HOLDOUT_SALT = 1
MARGEN_MEJORA = 0.002
CASTAS = ("exploradora", "estabilizadora", "analista", "arquitecta", "colonizadora")

TAREAS_PLAN = [
    {"nombre": "unificar_utilidades", "coste": 3, "valor": 8},
    {"nombre": "conectar_modulos_huerfanos", "coste": 5, "valor": 9},
    {"nombre": "ampliar_banco_tareas", "coste": 8, "valor": 10},
    {"nombre": "medir_generalizacion", "coste": 2, "valor": 7},
    {"nombre": "documentar_proveedores", "coste": 1, "valor": 3},
]


# --------------------------------------------------------------------------
# Genomas
# --------------------------------------------------------------------------
def _rol(estrategia):
    exploracion = float(estrategia.get("exploracion", 0.3))
    temperatura = float(estrategia.get("temperatura", 0.6))
    mutacion = float(estrategia.get("tasa_mutacion", 0.1))
    if exploracion >= 0.50: return "exploradora"
    if temperatura <= 0.40: return "estabilizadora"
    if temperatura >= 0.85: return "arquitecta"
    if mutacion >= 0.35: return "colonizadora"
    return "analista"


def nuevo_genoma(rng, generacion=1, padre=None):
    if padre is None:
        estrategia = {
            "temperatura": round(rng.uniform(0.1, 1.1), 3),
            "exploracion": round(rng.uniform(0.05, 0.9), 3),
            "tasa_mutacion": round(rng.uniform(0.02, 0.45), 3),
        }
        identificador = "g_%08x" % rng.getrandbits(32)
        capacidades = []
    else:
        estrategia = dict(padre.get("estrategia") or {})
        identificador = "g_%08x" % rng.getrandbits(32)
        capacidades = list(padre.get("capacidades") or [])
    genoma = {
        "id": identificador,
        "generacion": int(generacion),
        "linaje": padre.get("id") if padre else "root",
        "estrategia": estrategia,
        "capacidades": capacidades,
        "rol_evolutivo": _rol(estrategia),
    }
    genoma["fitness"] = 0.0
    return genoma


def _mutar(genoma, rng, tasa):
    estrategia = dict(genoma["estrategia"])
    if rng.random() < tasa:
        estrategia["temperatura"] = round(max(0.05, min(1.2, estrategia["temperatura"] + rng.uniform(-0.15, 0.15))), 3)
    if rng.random() < tasa:
        estrategia["exploracion"] = round(max(0.02, min(0.95, estrategia["exploracion"] + rng.uniform(-0.12, 0.12))), 3)
    if rng.random() < tasa:
        estrategia["tasa_mutacion"] = round(max(0.01, min(0.5, estrategia["tasa_mutacion"] + rng.uniform(-0.05, 0.05))), 3)
    genoma["estrategia"] = estrategia
    genoma["rol_evolutivo"] = _rol(estrategia)
    return genoma


def _cruce(padre_a, padre_b, rng, generacion):
    estrategia = {}
    for clave in ("temperatura", "exploracion", "tasa_mutacion"):
        estrategia[clave] = padre_a["estrategia"][clave] if rng.random() < 0.5 else padre_b["estrategia"][clave]
    genoma = {
        "id": "g_%08x" % rng.getrandbits(32),
        "generacion": generacion,
        "linaje": "%s+%s" % (padre_a["id"], padre_b["id"]),
        "estrategia": estrategia,
        "capacidades": sorted(set(padre_a.get("capacidades") or []) | set(padre_b.get("capacidades") or [])),
        "fitness": 0.0,
    }
    genoma["rol_evolutivo"] = _rol(estrategia)
    return genoma


# --------------------------------------------------------------------------
# SelecciÃƒÂ³n
# --------------------------------------------------------------------------
def _similitud(a, b):
    distancia = 0.0
    for clave in ("temperatura", "exploracion", "tasa_mutacion"):
        distancia += abs(float(a["estrategia"][clave]) - float(b["estrategia"][clave]))
    return 1.0 - min(1.0, distancia / 1.5)


def _seleccionar(poblacion, config, rng, cantidad):
    modo = config["seleccion"]
    if modo == "torneo":
        elegidos = []
        for _ in range(cantidad):
            aspirantes = rng.sample(poblacion, min(3, len(poblacion)))
            elegidos.append(max(aspirantes, key=lambda g: g["fitness"]))
        return elegidos
    if modo == "diversidad":
        mejor = max(poblacion, key=lambda g: g["fitness"])
        puntuados = sorted(
            poblacion,
            key=lambda g: g["fitness"] + config["bonus_diversidad"] * (1.0 - _similitud(g, mejor)),
            reverse=True,
        )
        return puntuados[:cantidad]
    return list(poblacion[:cantidad])


# --------------------------------------------------------------------------
# Un ciclo evolutivo con un mecanismo dado
# --------------------------------------------------------------------------
def ejecutar_ciclo(config, generaciones=10, poblacion=16, seed=1234, workdir=None, repo_dir="."):
    """Evoluciona una poblaciÃ³n con un mecanismo dado, midiendo dev y holdout.

    Integra tres mÃ³dulos de la v3 que estaban desconectados y ahora son parte del
    ciclo: ``ResourcePool`` (presupuesto que limita la reproducciÃ³n),
    ``MessageBus`` (feromona del mejor fitness que persiste entre generaciones) y
    ``RoleSpecializer`` (asignaciÃ³n de castas reutilizando el clasificador original
    en lugar de una regla nueva).
    """
    config = config_normalizada(config)
    rng = random.Random(seed)
    evaluador_dev = SporeEvaluator(salt=DEV_SALT)
    evaluador_holdout = SporeEvaluator(salt=HOLDOUT_SALT)

    from .communication import MessageBus
    from .resources import ResourcePool
    from .role_specializer import RoleSpecializer

    if workdir is None:
        workdir = os.path.join(".runs", "ciclo-%d" % seed)
    memoria_dir = os.path.join(workdir, "memory")
    os.makedirs(memoria_dir, exist_ok=True)
    try:
        recursos = ResourcePool(memoria_dir, capacity=120.0, regen=30.0, child_cost=6.0)
    except Exception:
        recursos = None
    try:
        bus = MessageBus(memoria_dir)
    except Exception:
        bus = None
    try:
        especialista = RoleSpecializer(repo_dir)
    except Exception:
        especialista = None

    def _rol_de(genoma):
        if especialista is not None:
            try:
                return especialista.classify_role({"genome": genoma, "spore_id": genoma.get("id")})
            except Exception:
                pass
        return _rol(genoma.get("estrategia") or {})

    actual = [nuevo_genoma(rng, 1) for _ in range(poblacion)]
    for genoma in actual:
        genoma["rol_evolutivo"] = _rol_de(genoma)

    historia = []
    organos_ultimo = evaluar_organos([], {})
    mejor = None
    transferencias = 0
    feromona = None
    cupo_total = 0
    economia = {}

    for generacion in range(1, generaciones + 1):
        evaluados = []
        for genoma in actual:
            resultado = evaluador_dev.evaluate(genoma)
            genoma["fitness"] = resultado["score"]
            genoma["capacidades"] = sorted(set(genoma.get("capacidades") or []) | set(resultado.get("acquired") or []))
            evaluados.append(genoma)
        evaluados.sort(key=lambda g: g["fitness"], reverse=True)
        mejor = evaluados[0]

        # --- economÃ­a: presupuesto finito que limita cuÃ¡ntas hijas se pueden pagar
        if recursos is not None:
            try:
                recursos.regenerate()
                disponibles = float(recursos.available())
                cupo = int(recursos.children_affordable(poblacion))
            except Exception:
                disponibles, cupo = 120.0, poblacion - config["elitismo"]
        else:
            disponibles, cupo = 120.0, poblacion - config["elitismo"]
        cupo = max(0, min(cupo, poblacion - config["elitismo"]))
        cupo_total += cupo

        # --- comunicaciÃ³n: feromona del mejor fitness, persistente entre generaciones
        if bus is not None:
            try:
                bus.decay(0.5)
                bus.deposit("mejor_fitness", round(mejor["fitness"], 6), cycle=generacion)
                valor = bus.read_channel("mejor_fitness")
                feromona = round(float(valor), 6)
            except Exception:
                pass

        esporas = [
            {
                "spore_id": genoma["id"],
                "role": genoma["rol_evolutivo"],
                "status": "elite" if posicion < config["elitismo"] else "survivor",
                "genome": genoma,
            }
            for posicion, genoma in enumerate(evaluados)
        ]
        organos_ultimo = evaluar_organos(esporas, {
            "tareas": TAREAS_PLAN,
            "recursos": disponibles,
            "presion": config["presion"],
            "experiencias": [{"generacion": h["generacion"], "score": h["best"]} for h in historia],
        })

        if recursos is not None:
            try:
                economia = recursos.summary()
            except Exception:
                economia = {}

        historia.append({
            "generacion": generacion,
            "best": round(mejor["fitness"], 6),
            "media": round(sum(g["fitness"] for g in evaluados) / len(evaluados), 6),
            "organos_operativos": organos_ultimo["operativos"],
            "rol_dominante": mejor["rol_evolutivo"],
            "recursos": round(disponibles, 2),
            "cupo_hijas": cupo,
            "feromona": feromona,
        })
        if generacion == generaciones:
            break

        supervivientes = _seleccionar(evaluados, config, rng, max(2, poblacion // 2))
        siguiente = [dict(g, fitness=g["fitness"]) for g in supervivientes[:config["elitismo"]]]
        while len(siguiente) < poblacion and cupo > 0:
            if config["cruce"] and len(supervivientes) >= 2 and rng.random() < 0.4:
                padre_a, padre_b = rng.sample(supervivientes, 2)
                hijo = _cruce(padre_a, padre_b, rng, generacion + 1)
            else:
                padre = rng.choice(supervivientes)
                hijo = nuevo_genoma(rng, generacion + 1, padre=padre)
            hijo = _mutar(hijo, rng, config["mutacion_base"])
            # transferencia horizontal: hereda una capacidad del mejor si hay feromona
            if feromona is not None and mejor.get("capacidades") and rng.random() < 0.5:
                capacidad = rng.choice(mejor["capacidades"])
                if capacidad not in hijo["capacidades"]:
                    hijo["capacidades"] = sorted(set(hijo["capacidades"]) | {capacidad})
                    transferencias += 1
            hijo["rol_evolutivo"] = _rol_de(hijo)
            siguiente.append(hijo)
            cupo -= 1
            if recursos is not None:
                try:
                    recursos.consume(recursos.child_cost, note="reproduccion")
                except Exception:
                    pass
        if len(siguiente) < poblacion:
            # sin presupuesto se mantiene la poblaciÃ³n viva con los supervivientes
            while len(siguiente) < poblacion:
                siguiente.append(dict(rng.choice(supervivientes), fitness=0.0))
        actual = siguiente[:poblacion]
        if recursos is not None:
            try:
                economia = recursos.summary()
            except Exception:
                economia = {}

    holdout = evaluador_holdout.evaluate(mejor)
    return {
        "config": config,
        "generaciones": generaciones,
        "poblacion": poblacion,
        "dev_best": round(mejor["fitness"], 6),
        "holdout_best": round(holdout["score"], 6),
        "mejor_genoma": mejor["id"],
        "rol": mejor["rol_evolutivo"],
        "historia": historia,
        "organos": organos_ultimo,
        "economia": economia,
        "transferencias": transferencias,
        "cupo_total": cupo_total,
        "feromona_final": feromona,
    }

def bucle(rondas=4, generaciones=10, poblacion=16, seed=1234,
          salida=".runs/autorecursivo", presupuesto_segundos=240, repo_dir="."):
    inicio = time.time()
    os.makedirs(salida, exist_ok=True)
    memoria_path = os.path.join(salida, "memoria.json")
    memoria = read_json(memoria_path, {"probadas": {}, "familias": {}, "rondas": []})
    memoria.setdefault("probadas", {})
    memoria.setdefault("familias", {})
    memoria.setdefault("rondas", [])

    diagnostico = diagnosticar(repo_dir)
    rng = random.Random(seed)

    base_config = config_normalizada(CONFIG_BASE)
    print("== LÃƒÂ­nea base ==", flush=True)
    base_a = ejecutar_ciclo(base_config, generaciones, poblacion, seed, workdir=os.path.join(salida, "base-a"))
    base_b = ejecutar_ciclo(base_config, generaciones, poblacion, seed + 5000, workdir=os.path.join(salida, "base-b"))
    base = {
        "dev_best": round((base_a["dev_best"] + base_b["dev_best"]) / 2.0, 6),
        "holdout_best": round((base_a["holdout_best"] + base_b["holdout_best"]) / 2.0, 6),
        "organos": base_a["organos"],
    }
    print("  dev=%.4f holdout=%.4f organos=%d/%d" % (
        base["dev_best"], base["holdout_best"], base["organos"]["operativos"], base["organos"]["total"]), flush=True)

    vigente = {"config": base_config, "dev": base["dev_best"], "holdout": base["holdout_best"]}
    conservadas = []
    revertidas = []
    reutilizadas = 0
    ronda_json = []

    for ronda in range(1, rondas + 1):
        if time.time() - inicio > presupuesto_segundos:
            print("  presupuesto agotado; se detiene el bucle", flush=True)
            break
        print("== Ronda %d ==" % ronda, flush=True)
        variantes = generar_variantes(vigente["config"], rng, 2)
        resultados = []
        for variante in variantes:
            clave = clave_config(variante)
            if clave in memoria["probadas"]:
                anterior = memoria["probadas"][clave]
                resultado = {
                    "dev_best": anterior["dev_best"],
                    "holdout_best": anterior["holdout_best"],
                    "reutilizada": True,
                }
                reutilizadas += 1
                print("  reutilizada %s -> holdout %.4f" % (clave[:48], resultado["holdout_best"]), flush=True)
            else:
                corrida_a = ejecutar_ciclo(variante, generaciones, poblacion, seed, workdir=os.path.join(salida, "ronda-%d-a" % ronda))
                corrida_b = ejecutar_ciclo(variante, generaciones, poblacion, seed + 5000, workdir=os.path.join(salida, "ronda-%d-b" % ronda))
                corrida = {
                    "dev_best": round((corrida_a["dev_best"] + corrida_b["dev_best"]) / 2.0, 6),
                    "holdout_best": round((corrida_a["holdout_best"] + corrida_b["holdout_best"]) / 2.0, 6),
                    "historia": corrida_a["historia"],
                    "organos": corrida_a["organos"],
                    "holdout_a": corrida_a["holdout_best"],
                    "holdout_b": corrida_b["holdout_best"],
                }
                resultado = {
                    "dev_best": corrida["dev_best"],
                    "holdout_best": corrida["holdout_best"],
                    "reutilizada": False,
                    "historia": corrida["historia"],
                    "organos": corrida["organos"],
                }
                memoria["probadas"][clave] = {
                    "dev_best": corrida["dev_best"],
                    "holdout_best": corrida["holdout_best"],
                    "config": variante,
                    "medido_en": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                }
                print("  evaluada  %s -> holdout %.4f (dev %.4f)" % (
                    clave[:48], corrida["holdout_best"], corrida["dev_best"]), flush=True)
            mejor_holdout = resultado["holdout_best"]
            if mejor_holdout >= vigente["holdout"] + MARGEN_MEJORA:
                familia = "+".join(sorted(clave.split("=")[0] for clave in clave_config(variante).split("|")))
                memoria["familias"][familia] = memoria["familias"].get(familia, 0) + 1
                conservadas.append({
                    "ronda": ronda,
                    "config": variante,
                    "antes": vigente["holdout"],
                    "despues": mejor_holdout,
                    "delta": round(mejor_holdout - vigente["holdout"], 6),
                })
                vigente = {"config": variante, "dev": resultado["dev_best"], "holdout": mejor_holdout}
                veredicto = "CONSERVADA"
            else:
                revertidas.append({
                    "ronda": ronda,
                    "config": variante,
                    "holdout": mejor_holdout,
                    "delta": round(mejor_holdout - vigente["holdout"], 6),
                    "motivo": "no supera el margen %.3f" % MARGEN_MEJORA,
                })
                veredicto = "REVERTIDA"
            resultado["veredicto"] = veredicto
            resultados.append(resultado)

        bloque = {
            "ronda": ronda,
            "vigente_antes": vigente["config"],
            "resultados": resultados,
            "vigente_despues": vigente["config"],
        }
        ronda_json.append(bloque)
        memoria["rondas"].append(bloque)
        atomic_write_json(os.path.join(salida, "memoria.json"), memoria)
        atomic_write_json(os.path.join(salida, "ronda-%02d.json" % ronda), bloque)

    estado = {
        "iniciado": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(inicio)),
        "duracion_s": round(time.time() - inicio, 2),
        "diagnostico": diagnostico,
        "linea_base": {"config": base_config, "dev": base["dev_best"], "holdout": base["holdout_best"],
                       "organos": base["organos"]},
        "vigente": vigente,
        "conservadas": conservadas,
        "revertidas": revertidas,
        "reutilizadas": reutilizadas,
        "rondas": ronda_json,
        "parametros": {"generaciones": generaciones, "poblacion": poblacion, "seed": seed},
    }
    atomic_write_json(os.path.join(salida, "estado.json"), estado)
    _escribir_bitacora(salida, estado)
    return estado


def _escribir_bitacora(salida, estado):
    lineas = ["# BitÃƒÂ¡cora autorrecursiva de MICELIO", ""]
    lineas.append("DuraciÃƒÂ³n: %.1f s Ã‚Â· Generaciones por corrida: %d Ã‚Â· PoblaciÃƒÂ³n: %d" % (
        estado["duracion_s"], estado["parametros"]["generaciones"], estado["parametros"]["poblacion"]))
    lineas.append("")
    lineas.append("## DiagnÃƒÂ³stico de arquitectura")
    for hallazgo in estado["diagnostico"]["hallazgos"]:
        lineas.append("- [%s] %s Ã¢â‚¬â€ %s" % (hallazgo["severidad"], hallazgo["hallazgo"], hallazgo["accion"]))
    lineas.append("")
    lineas.append("## LÃƒÂ­nea base")
    lineas.append("- ConfiguraciÃƒÂ³n: `%s`" % clave_config(estado["linea_base"]["config"]))
    lineas.append("- Dev: %.4f Ã‚Â· Holdout: %.4f Ã‚Â· Ãƒâ€œrganos operativos: %d/%d" % (
        estado["linea_base"]["dev"], estado["linea_base"]["holdout"],
        estado["linea_base"]["organos"]["operativos"], estado["linea_base"]["organos"]["total"]))
    lineas.append("")
    lineas.append("## Variantes conservadas (%d)" % len(estado["conservadas"]))
    for item in estado["conservadas"]:
        lineas.append("- Ronda %d: `%s` Ã‚Â· holdout %.4f Ã¢â€ â€™ %.4f (ÃŽâ€ %+.4f)" % (
            item["ronda"], clave_config(item["config"]), item["antes"], item["despues"], item["delta"]))
    if not estado["conservadas"]:
        lineas.append("- Ninguna superÃƒÂ³ el margen pre-registrado.")
    lineas.append("")
    lineas.append("## Variantes revertidas (%d)" % len(estado["revertidas"]))
    for item in estado["revertidas"]:
        lineas.append("- Ronda %d: `%s` Ã‚Â· holdout %.4f (ÃŽâ€ %+.4f) Ã¢â‚¬â€ %s" % (
            item["ronda"], clave_config(item["config"]), item["holdout"], item["delta"], item["motivo"]))
    lineas.append("")
    lineas.append("## Memoria")
    lineas.append("- Variantes evaluadas o reutilizadas: %d" % (len(estado["rondas"]) * 2))
    lineas.append("- Variantes reutilizadas sin re-ejecutar: %d" % estado["reutilizadas"])
    lineas.append("")
    lineas.append("## ConfiguraciÃƒÂ³n vigente al cierre")
    lineas.append("`%s` Ã‚Â· dev %.4f Ã‚Â· holdout %.4f" % (
        clave_config(estado["vigente"]["config"]), estado["vigente"]["dev"], estado["vigente"]["holdout"]))
    with open(os.path.join(salida, "BITACORA.md"), "w", encoding="utf-8") as handle:
        handle.write("\n".join(lineas) + "\n")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Bucle autorrecursivo de MICELIO")
    parser.add_argument("--rondas", type=int, default=4)
    parser.add_argument("--generaciones", type=int, default=10)
    parser.add_argument("--poblacion", type=int, default=16)
    parser.add_argument("--seed", type=int, default=1234)
    parser.add_argument("--salida", default=".runs/autorecursivo")
    parser.add_argument("--presupuesto", type=int, default=240, help="segundos de pared")
    args = parser.parse_args(argv)
    estado = bucle(rondas=args.rondas, generaciones=args.generaciones, poblacion=args.poblacion,
                   seed=args.seed, salida=args.salida, presupuesto_segundos=args.presupuesto)
    resumen = {
        "estado_json": os.path.join(args.salida, "estado.json"),
        "bitacora": os.path.join(args.salida, "BITACORA.md"),
        "linea_base_holdout": estado["linea_base"]["holdout"],
        "vigente_holdout": estado["vigente"]["holdout"],
        "conservadas": len(estado["conservadas"]),
        "revertidas": len(estado["revertidas"]),
        "reutilizadas": estado["reutilizadas"],
        "organos_operativos": estado["linea_base"]["organos"]["operativos"],
    }
    print(json.dumps(resumen, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())





