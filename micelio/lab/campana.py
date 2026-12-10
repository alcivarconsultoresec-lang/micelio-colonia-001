"""Campana de estres GAME-001 sobre el laboratorio general."""

import argparse
import json
import os
import time

from .estadistica import bootstrap_diferencias, holm, resumen, tamano_efecto
from .motor import Motor
from .sujetos import Game001Sujeto

PERFILES = {
    "pilot": {"entrenamientos": 3, "episodios": 200, "semillas_eval": 20,
              "variantes": ["ninguna", "ruido"]},
    "standard": {"entrenamientos": 10, "episodios": 1000, "semillas_eval": 200,
                 "variantes": ["ninguna", "ruido"]},
    "full": {"entrenamientos": 30, "episodios": 10000, "semillas_eval": 1000,
             "variantes": ["ninguna", "ruido"]},
}
ESTRATEGIAS = ["agente", "aleatorio", "wait", "impulso"]


def ejecutar(perfil="pilot", salida=".runs/lab", max_segundos=None):
    cfg = PERFILES[perfil]
    experimento = "GAME001-%s-%s" % (perfil, time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()))
    motor = Motor(salida, experimento, {"perfil": perfil, **cfg,
                                        "semillas": list(range(1000, 1000 + cfg["semillas_eval"]))},
                  "python -m micelio.lab.campana --perfil %s --salida %s" % (perfil, salida))
    sujeto = Game001Sujeto()
    familias = sujeto.familias()
    modelos = {}

    def tarea_entreno(semilla):
        def correr():
            inicio = time.time()
            agente = sujeto.entrenar(cfg["episodios"], semilla)
            ruta = os.path.join(motor.evidencia.raiz, "modelo_%d.json" % semilla)
            agente.guardar(ruta)
            modelos[semilla] = agente
            return {"episodios": cfg["episodios"], "modelo": ruta,
                    "segundos": round(time.time() - inicio, 2)}
        return correr

    def tarea_eval(semilla_modelo, semilla, familia, variante, estrategia):
        def correr():
            agente = modelos.get(semilla_modelo)
            if agente is None:
                from ..game001.qlearning import AgenteQ
                agente = AgenteQ.cargar(os.path.join(
                    motor.evidencia.raiz, "modelo_%d.json" % semilla_modelo))
                agente.epsilon = 0.0
            return sujeto.evaluar(agente, familia, semilla, estrategia, variante)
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
    resumen_lote = motor.ejecutar(tareas, limite_segundos=max_segundos)
    filas = {}
    if os.path.exists(motor.ruta):
        with open(motor.ruta, "r", encoding="utf-8") as fh:
            for linea in fh:
                datos = json.loads(linea)
                if datos["estado"] == "ok" and datos["id"].startswith("eval:"):
                    _, sm, semilla, familia, variante, estrategia = datos["id"].split(":")
                    filas.setdefault((int(sm), int(semilla), familia, variante), {})[estrategia] = datos["resultado"]
    analisis = {}
    difs_globales = []
    for clave, valores in filas.items():
        if "agente" not in valores or "aleatorio" not in valores:
            continue
        difs = {ctrl: valores["agente"]["equidad"] - valores[ctrl]["equidad"]
                for ctrl in ("aleatorio", "wait", "impulso") if ctrl in valores}
        analisis[str(clave)] = {"diferencias": difs}
        difs_globales.extend(difs.values())
    p = {}
    resumen_est = {}
    if difs_globales:
        resumen_est = {"n": len(difs_globales), "media": sum(difs_globales) / len(difs_globales),
                       "sd": (sum((x - sum(difs_globales) / len(difs_globales)) ** 2 for x in difs_globales) / len(difs_globales)) ** 0.5,
                       "min": min(difs_globales), "max": max(difs_globales),
                       "tamano_efecto": tamano_efecto(difs_globales)}
    resumen_final = {"experimento": experimento, "perfil": perfil, "lote": resumen_lote,
                     "combinaciones": len(filas), "diferencias_globales": resumen_est,
                     "estado": "completo" if resumen_lote["pendientes"] == 0 else "parcial"}
    motor.evidencia.guardar("resumen.json", resumen_final)
    with open(os.path.join(motor.evidencia.raiz, "informe.md"), "w", encoding="utf-8") as fh:
        fh.write("# Campana %s\n\n" % experimento)
        fh.write("- Perfil: %s\n- Lote: %s\n- Combinaciones evaluadas: %d\n" % (
            perfil, json.dumps(resumen_lote, ensure_ascii=False), len(filas)))
        fh.write("- Diferencias: %s\n\n" % json.dumps(resumen_est, ensure_ascii=False))
        fh.write("Estado: %s. Resultados crudos en resultados.jsonl; no todos los "
                 "objetivos de la campana completa se han ejecutado.\n" %
                 resumen_final["estado"])
    print(json.dumps(resumen_final, ensure_ascii=False), flush=True)
    return resumen_final


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--perfil", default="pilot", choices=list(PERFILES))
    parser.add_argument("--salida", default=".runs/lab")
    parser.add_argument("--max-segundos", type=float, default=None)
    args = parser.parse_args()
    ejecutar(args.perfil, args.salida, args.max_segundos)
