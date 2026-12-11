"""Experimento A/B: espora que aprende vs control congelado, con datos no vistos."""

import argparse
import json
import os
import statistics
import time

from ..game001.escenarios import FAMILIAS
from ..lab.estadistica import bootstrap_diferencias
from .dashboard import render
from .entorno import EntornoEspora
from .espora import Espora


def _episodio(espora, familia, seed, aprender=True):
    env = EntornoEspora(familia, seed)
    acciones, recompensas = 0, 0.0
    while not env.game.done:
        estado, legales = env.percibir()
        if aprender:
            accion, _ = espora.decidir(estado, legales)
        else:
            accion, _ = espora.decidir(estado, legales)
        siguiente, legales2, recompensa, terminado = env.actuar(accion)
        if aprender:
            espora.aprender(estado, accion, recompensa, siguiente, legales2, terminado)
        acciones += 1
        recompensas += recompensa
    r = env.resultado()
    r.update({"acciones": acciones, "recompensas": recompensas})
    return r


def _entrenar(espora, episodios, semilla_base):
    familias = list(FAMILIAS)
    for i in range(1, episodios + 1):
        familia = familias[(i + semilla_base) % len(familias)]
        yield i, _episodio(espora, familia, semilla_base * 1000 + i, aprender=espora.aprendizaje)


def _evaluar(espora, familias, semillas):
    salida = []
    modo = espora.aprendizaje
    espora.aprendizaje = False  # evaluar no debe modificar el aprendizaje
    for familia in familias:
        for seed in semillas:
            salida.append(_episodio(espora, familia, seed, aprender=False))
    espora.aprendizaje = modo
    return salida


def ejecutar(entrenamientos=3, episodios=300, eval_semillas=30, salida=".runs/espora"):
    os.makedirs(salida, exist_ok=True)
    ruta_dash = os.path.join(salida, "tablero.html")
    ruta_estado = os.path.join(salida, "estado.json")
    ruta_eventos = os.path.join(salida, "eventos.jsonl")
    familias_eval = list(FAMILIAS)[:5]
    semillas_eval = list(range(1000, 1000 + eval_semillas))
    estado = {"ciclo": 0, "espora_a": "", "modo_a": "aprende", "espora_b": "",
              "modo_b": "congelada", "actualizaciones_a": 0, "actualizaciones_b": 0,
              "acciones_a": 0, "mejora": "pendiente", "capacidad": ""}
    eventos = []
    pares, antes, controles = [], [], []

    def guardar_estado():
        with open(ruta_estado, "w", encoding="utf-8") as fh:
            json.dump(estado, fh, ensure_ascii=False)
        render(ruta_dash, estado, eventos)

    for entrenamiento in range(1, entrenamientos + 1):
        semilla_base = entrenamiento
        a = Espora(semilla=semilla_base, aprendizaje=True)
        b = Espora(semilla=semilla_base, aprendizaje=False)
        estado.update({"espora_a": a.identidad, "espora_b": b.identidad})
        for ciclo, _ in _entrenar(a, episodios, semilla_base):
            estado["ciclo"] += 1
            estado["actualizaciones_a"] = a.actualizaciones
            estado["acciones_a"] = a.experiencias
            if ciclo % 10 == 0:
                eventos.append({"ciclo": estado["ciclo"], "evento": "entrenamiento",
                                "detalle": "A actualizaciones=%d" % a.actualizaciones,
                                "ts": time.strftime("%H:%M:%S")})
                guardar_estado()
        for ciclo, _ in _entrenar(b, episodios, semilla_base):
            estado["ciclo"] += 1
            estado["actualizaciones_b"] = b.actualizaciones
            if ciclo % 20 == 0:
                guardar_estado()
        eval_a = _evaluar(a, familias_eval, semillas_eval)
        eval_b = _evaluar(b, familias_eval, semillas_eval)
        media_a = statistics.mean(r["equidad"] for r in eval_a)
        media_b = statistics.mean(r["equidad"] for r in eval_b)
        pares.append(media_a - media_b)
        antes.append({"entrenamiento": entrenamiento, "media_a": media_a,
                      "media_b": media_b, "delta": media_a - media_b,
                      "actualizaciones_a": a.actualizaciones,
                      "actualizaciones_b": b.actualizaciones})
        eventos.append({"ciclo": estado["ciclo"], "evento": "evaluacion",
                        "detalle": "A=%.4f B=%.4f" % (media_a, media_b),
                        "ts": time.strftime("%H:%M:%S")})
        guardar_estado()
        try:
            a.guardar(os.path.join(salida, "espora_a_%d.json" % entrenamiento))
        except Exception:  # noqa: BLE001
            pass
    dif = [x["delta"] for x in antes]
    bs = bootstrap_diferencias(dif) if len(dif) >= 3 else {"ic95": [None, None],
                                                          "p_bilateral": 1.0}
    estado["mejora"] = "%.4f" % statistics.mean(dif) if dif else "pendiente"
    estado["capacidad"] = "A actualiza %d; B actualiza 0" % sum(
        x["actualizaciones_a"] for x in antes)
    guardar_estado()
    resultado = {"entrenamientos": entrenamientos, "episodios_por_entrenamiento": episodios,
                 "eval_semillas": eval_semillas, "detalle": antes,
                 "media_delta_a_menos_b": statistics.mean(dif) if dif else 0.0,
                 "ic95": bs.get("ic95"), "p_bilateral": bs.get("p_bilateral"),
                 "sin_red": True, "sin_clave": True,
                 "total_episodios": entrenamientos * 2 * episodios + 2 * entrenamientos * len(familias_eval) * len(semillas_eval)}
    with open(os.path.join(salida, "resultado.json"), "w", encoding="utf-8") as fh:
        json.dump(resultado, fh, indent=2, ensure_ascii=False)
    with open(ruta_eventos, "a", encoding="utf-8") as fh:
        for e in eventos:
            fh.write(json.dumps(e, ensure_ascii=False) + "\n")
    print(json.dumps(resultado, ensure_ascii=False, indent=2), flush=True)
    return resultado


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--entrenamientos", type=int, default=3)
    parser.add_argument("--episodios", type=int, default=300)
    parser.add_argument("--eval-semillas", type=int, default=30)
    parser.add_argument("--salida", default=".runs/espora")
    args = parser.parse_args()
    ejecutar(args.entrenamientos, args.episodios, args.eval_semillas, args.salida)
