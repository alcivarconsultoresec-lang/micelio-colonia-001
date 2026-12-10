"""Matriz experimental GAME-001C: perfiles, baselines y metricas pareadas."""

import argparse
import json
import math
import os
import random
import statistics
import time

from .environment import Game001
from .escenarios import FAMILIAS, generar
from .providers import BarProvider
from .qlearning import AgenteQ


PERFILES = {
    "smoke": {"episodios": 100, "entrenamientos": 2, "eval_semillas": 20},
    "standard": {"episodios": 400, "entrenamientos": 4, "eval_semillas": 100},
    "full": {"episodios": 2000, "entrenamientos": 10, "eval_semillas": 300},
}


def _episodio(agente, familia, seed, aprender=True):
    esc = generar(familia, seed)
    game = Game001(provider=BarProvider(esc["bars"]), episode_length=240,
                   window=8, fee=esc["fee"])
    obs = game.reset(seed=seed)
    while not game.done:
        if aprender:
            accion = agente.elegir(obs, tuple(obs["actions"]))
        else:
            accion = agente.elegir(obs, tuple(obs["actions"]))
        obs2, recompensa, done, _ = game.step(accion)
        if aprender:
            agente.aprender(obs, accion, recompensa, obs2, tuple(obs2["actions"]), done)
        obs = obs2
    return {"equidad": game.equity(), "operaciones": len(game.closed_trades)}


def _politica_wait(obs):
    return "WAIT"


def _politica_aleatoria(rng):
    return lambda obs: rng.choice(list(obs["actions"]))


def _politica_impulso(obs):
    if obs["position"] is not None:
        return "CLOSE"
    cierres = [b["close"] for b in obs["bars"][-4:]]
    if len(cierres) < 4:
        return "WAIT"
    if cierres[-1] > cierres[0] and "OPEN_LONG" in obs["actions"]:
        return "OPEN_LONG"
    if cierres[-1] < cierres[0] and "OPEN_SHORT" in obs["actions"]:
        return "OPEN_SHORT"
    return "WAIT"


def _jugar(familia, seed, politica):
    esc = generar(familia, seed)
    game = Game001(provider=BarProvider(esc["bars"]), episode_length=240,
                   window=8, fee=esc["fee"])
    obs = game.reset(seed=seed)
    while not game.done:
        accion = politica(obs)
        if accion not in obs["actions"]:
            accion = "WAIT"
        obs, _, done, _ = game.step(accion)
    return {"equidad": game.equity(), "operaciones": len(game.closed_trades)}


def _metrica(valores):
    if not valores:
        return {"n": 0}
    ordenados = sorted(valores)
    return {"n": len(ordenados), "media": round(statistics.mean(ordenados), 4),
            "mediana": round(statistics.median(ordenados), 4),
            "sd": round(statistics.pstdev(ordenados), 4) if len(ordenados) > 1 else 0.0,
            "p10": round(ordenados[int(0.10 * (len(ordenados) - 1))], 4),
            "p90": round(ordenados[int(0.90 * (len(ordenados) - 1))], 4)}


def ejecutar(perfil="standard", salida=".runs/game001c", semilla_base=1000):
    cfg = PERFILES[perfil]
    os.makedirs(salida, exist_ok=True)
    familias = list(FAMILIAS)
    semillas_eval = list(range(semilla_base, semilla_base + cfg["eval_semillas"]))
    inicio = time.time()
    modelos = []
    for entrenamiento in range(1, cfg["entrenamientos"] + 1):
        agente = AgenteQ(semilla=entrenamiento)
        for episodio in range(1, cfg["episodios"] + 1):
            familia = familias[(episodio + entrenamiento) % len(familias)]
            _episodio(agente, familia, 1 + (episodio % 200))
        agente.epsilon = 0.0
        resultados = {}
        for familia in familias:
            agente_vals = []
            for seed in semillas_eval:
                agente_vals.append(_episodio(agente, familia, seed, aprender=False)["equidad"])
            base_wait = [_jugar(familia, s, _politica_wait)["equidad"] for s in semillas_eval]
            base_rand = [_jugar(familia, s, _politica_aleatoria(random.Random(s)))["equidad"]
                         for s in semillas_eval]
            base_imp = [_jugar(familia, s, _politica_impulso)["equidad"] for s in semillas_eval]
            difs = {
                "wait": sum(a - b for a, b in zip(agente_vals, base_wait)) / len(semillas_eval),
                "aleatorio": sum(a - b for a, b in zip(agente_vals, base_rand)) / len(semillas_eval),
                "impulso": sum(a - b for a, b in zip(agente_vals, base_imp)) / len(semillas_eval),
            }
            resultados[familia] = {"agente": _metrica(agente_vals),
                                   "wait": _metrica(base_wait),
                                   "aleatorio": _metrica(base_rand),
                                   "impulso": _metrica(base_imp),
                                   "diferencias": {k: round(v, 4) for k, v in difs.items()}}
        modelos.append({"entrenamiento": entrenamiento, "familias": resultados})
    media_global = {familia: statistics.mean(m["familias"][familia]["diferencias"]["aleatorio"]
                                             for m in modelos) for familia in familias}
    registro = {"perfil": perfil, "config": cfg, "familias": familias,
                "semillas_eval": [semillas_eval[0], semillas_eval[-1]],
                "modelos": modelos, "media_global_vs_aleatorio": media_global,
                "segundos": round(time.time() - inicio, 1),
                "sin_red": True, "sin_clave": True}
    with open(os.path.join(salida, "matriz.json"), "w", encoding="utf-8") as fh:
        json.dump(registro, fh, indent=2)
    resumen = {f: round(media_global[f], 3) for f in familias}
    print(json.dumps({"perfil": perfil, "segundos": registro["segundos"],
                      "media_global_vs_aleatorio": resumen}, ensure_ascii=False), flush=True)
    return registro


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--perfil", default="standard", choices=list(PERFILES))
    parser.add_argument("--salida", default=".runs/game001c")
    args = parser.parse_args()
    ejecutar(args.perfil, args.salida)

