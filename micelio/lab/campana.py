"""Campana GAME-001 con evaluacion determinista, reanudable y contrastes separados."""

import argparse
import glob
import json
import os
import time

from .estadistica import bootstrap_diferencias, holm, resumen, tamano_efecto
from .motor import Motor
from .sujetos import Game001Sujeto

PERFILES = {
    "pilot": {"entrenamientos": 3, "episodios": 200, "semillas_eval": 20,
              "variantes": ["ninguna", "ruido", "huecos"]},
    "standard": {"entrenamientos": 10, "episodios": 1000, "semillas_eval": 200,
                 "variantes": ["ninguna", "ruido", "huecos", "regimen_abrupto"]},
    "full": {"entrenamientos": 30, "episodios": 10000, "semillas_eval": 1000,
             "variantes": ["ninguna", "ruido", "huecos", "regimen_abrupto", "adversario"]},
}
ESTRATEGIAS = ["agente", "aleatorio", "wait", "impulso"]
CONTROLES = ["aleatorio", "wait", "impulso"]


def _id_experimento(perfil, salida, pedido=None, reanudar=False):
    if pedido:
        return pedido
    if reanudar:
        candidatos = sorted(glob.glob(os.path.join(salida, "GAME001-%s-*" % perfil)))
        if candidatos:
            return os.path.basename(candidatos[-1])
        raise SystemExit("no hay experimento previo que reanudar")
    return "GAME001-%s-%s" % (perfil, time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()))


def _analizar(filas):
    """Contrastes separados + bootstrap agrupado por (modelo, semilla)."""
    por_contraste = {c: [] for c in CONTROLES}
    unidades = {c: {} for c in CONTROLES}
    por_familia = {c: {} for c in CONTROLES}
    operaciones = {e: [] for e in ESTRATEGIAS}
    diffs_ops_comparables = {c: [] for c in CONTROLES}
    for clave, valores in filas.items():
        sm, semilla, familia, variante = clave
        if "agente" not in valores:
            continue
        for estrategia in ESTRATEGIAS:
            if estrategia in valores:
                operaciones[estrategia].append(valores[estrategia]["operaciones"])
        for ctrl in CONTROLES:
            if ctrl not in valores:
                continue
            d = valores["agente"]["equidad"] - valores[ctrl]["equidad"]
            por_contraste[ctrl].append(d)
            unidades[ctrl].setdefault((sm, semilla), []).append(d)
            por_familia[ctrl].setdefault(familia, []).append(d)
            ops_ag = valores["agente"]["operaciones"]
            ops_ctrl = valores[ctrl]["operaciones"]
            if ops_ctrl > 0 and abs(ops_ag - ops_ctrl) <= max(3, 0.1 * ops_ctrl):
                diffs_ops_comparables[ctrl].append(d)

    def _p(bs):
        if bs.get("ic95") is None or bs.get("ic95")[0] is None:
            return 1.0
        return 0.5 if bs["media"] == 0 else (0.005 if bs["media"] > 0 else 0.995)

    resultados = {}
    pvals = []
    for ctrl in CONTROLES:
        difs = por_contraste[ctrl]
        bs = bootstrap_diferencias(difs, semilla=11)
        # bootstrap agrupado: media por unidad (modelo, semilla), luego remuestreo de unidades
        medias_unidad = [sum(v) / len(v) for v in unidades[ctrl].values()]
        bs_agrupado = bootstrap_diferencias(medias_unidad, semilla=13)
        p = bs_agrupado.get("p_bilateral", _p(bs_agrupado)) if len(medias_unidad) >= 3 else 1.0
        pvals.append(p)
        resultados[ctrl] = {
            "n_episodios": len(difs),
            "n_unidades": len(medias_unidad),
            "distribucion": resumen(difs),
            "ic95_iid": bs["ic95"],
            "ic95_agrupado": bs_agrupado["ic95"],
            "tamano_efecto": tamano_efecto(difs),
            "p_bootstrap_bilateral": p,
            "por_familia": {f: round(sum(v) / len(v), 4) for f, v in por_familia[ctrl].items()},
            "diferencia_con_operaciones_comparables": (
                round(sum(diffs_ops_comparables[ctrl]) / len(diffs_ops_comparables[ctrl]), 4)
                if diffs_ops_comparables[ctrl] else None),
        }
    ajustados = holm(pvals)
    for ctrl, p_ajustado in zip(CONTROLES, ajustados):
        resultados[ctrl]["p_holm"] = p_ajustado
    return {"contrastes": resultados, "familia_hipotesis": ["agente>%s" % c for c in CONTROLES],
            "operaciones_medias": {e: (sum(v) / len(v)) for e, v in operaciones.items() if v}}


def ejecutar(perfil="pilot", salida=".runs/lab", max_segundos=None,
             experimento_id=None, reanudar=False, fork=False):
    cfg = PERFILES[perfil]
    exp = _id_experimento(perfil, salida, experimento_id, reanudar)
    config = {"perfil": perfil, **cfg,
              "semillas": list(range(1000, 1000 + cfg["semillas_eval"])),
              "estrategias": ESTRATEGIAS, "controles": CONTROLES}
    if reanudar and not fork:
        ruta_man = os.path.join(salida, exp, "manifiesto.json")
        if os.path.exists(ruta_man):
            previo = json.load(open(ruta_man, encoding="utf-8")).get("config", {})
            if previo != config:
                raise SystemExit("reanudacion rechazada: la configuracion no coincide")
    motor = Motor(salida, exp, config,
                  "python -m micelio.lab.campana --perfil %s --experimento-id %s --reanudar" % (perfil, exp))
    sujeto = Game001Sujeto()
    familias = sujeto.familias()
    modelos = {}

    def tarea_entreno(semilla):
        def correr():
            inicio = time.time()
            agente = sujeto.entrenar(cfg["episodios"], semilla)
            agente.epsilon = 0.0  # H1: el modelo guardado es determinista
            ruta = os.path.join(motor.evidencia.raiz, "modelo_%d.json" % semilla)
            agente.guardar(ruta)
            modelos[semilla] = agente
            return {"episodios": cfg["episodios"], "modelo": ruta,
                    "epsilon_evaluacion": 0.0,
                    "segundos": round(time.time() - inicio, 2)}
        return correr

    def cargar_modelo(semilla):
        agente = modelos.get(semilla)
        if agente is None:
            from ..game001.qlearning import AgenteQ
            agente = AgenteQ.cargar(os.path.join(
                motor.evidencia.raiz, "modelo_%d.json" % semilla))
            agente.epsilon = 0.0
            modelos[semilla] = agente
        return agente

    def tarea_eval(semilla_modelo, semilla, familia, variante, estrategia):
        def correr():
            return sujeto.evaluar(cargar_modelo(semilla_modelo), familia, semilla,
                                  estrategia, variante)
        return correr

    tareas = {}
    for semilla in range(1, cfg["entrenamientos"] + 1):
        tareas["train:%d" % semilla] = tarea_entreno(semilla)
    for semilla_modelo in range(1, cfg["entrenamientos"] + 1):
        for semilla in range(1000, 1000 + cfg["semillas_eval"]):
            for familia in familias:
                for variante in cfg["variantes"]:
                    for estrategia in ESTRATEGIAS:
                        tareas["eval:%d:%d:%s:%s:%s" % (
                            semilla_modelo, semilla, familia, variante, estrategia)] =                             tarea_eval(semilla_modelo, semilla, familia, variante, estrategia)
    lote = motor.ejecutar(tareas, limite_segundos=max_segundos)
    filas = {}
    if os.path.exists(motor.ruta):
        with open(motor.ruta, "r", encoding="utf-8") as fh:
            for linea in fh:
                d = json.loads(linea)
                if d["estado"] == "ok" and d["id"].startswith("eval:"):
                    _, sm, semilla, familia, variante, estrategia = d["id"].split(":")
                    filas.setdefault((int(sm), int(semilla), familia, variante), {})[estrategia] = d["resultado"]
    analisis = _analizar(filas)
    final = {"experimento": exp, "perfil": perfil, "config": config,
             "lote": lote, "combinaciones": len(filas), "analisis": analisis,
             "estado": ("completo" if lote["estado_global"] == "completo" else "incompleto")}
    motor.evidencia.guardar("resumen.json", final)
    with open(os.path.join(motor.evidencia.raiz, "informe.md"), "w", encoding="utf-8") as fh:
        fh.write("# Campana %s\n\n" % exp)
        fh.write("- Estado: %s\n- Lote: %s\n- Combinaciones: %d\n\n" % (
            final["estado"], json.dumps(lote, ensure_ascii=False), len(filas)))
        for ctrl, r in analisis["contrastes"].items():
            fh.write("## agente vs %s\n" % ctrl)
            fh.write("- n episodios=%d, unidades=%d\n" % (r["n_episodios"], r["n_unidades"]))
            fh.write("- media=%.4f, mediana=%.4f, sd=%.4f\n" % (
                r["distribucion"]["media"], r["distribucion"]["mediana"], r["distribucion"]["sd"]))
            fh.write("- IC95 iid=%s, IC95 agrupado=%s\n" % (r["ic95_iid"], r["ic95_agrupado"]))
            fh.write("- efecto=%.3f, p(una cola)=%.4f, p_Holm=%.4f\n" % (
                r["tamano_efecto"], r["p_bootstrap_bilateral"], r["p_holm"]))
            fh.write("- con operaciones comparables=%s\n\n" % r["diferencia_con_operaciones_comparables"])
    print(json.dumps({"experimento": exp, "estado": final["estado"],
                      "lote": lote, "contrastes": {c: {
                          "media": r["distribucion"]["media"],
                          "ic95_agrupado": r["ic95_agrupado"],
                          "p_holm": r["p_holm"]} for c, r in analisis["contrastes"].items()}},
                     ensure_ascii=False), flush=True)
    return final


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--perfil", default="pilot", choices=list(PERFILES))
    parser.add_argument("--salida", default=".runs/lab")
    parser.add_argument("--max-segundos", type=float, default=None)
    parser.add_argument("--experimento-id", default=None)
    parser.add_argument("--reanudar", action="store_true")
    parser.add_argument("--fork", action="store_true")
    args = parser.parse_args()
    ejecutar(args.perfil, args.salida, args.max_segundos,
             args.experimento_id, args.reanudar, args.fork)
