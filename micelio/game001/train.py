"""Local training/evaluation CLI for GAME-001B. No network, no API keys."""

import argparse
import json
import os
import random
import time

from .environment import Game001
from .qlearning import AgenteQ


def _politica_aleatoria(obs, semilla):
    acciones = obs["actions"]
    return random.Random(semilla).choice(list(acciones))


def _episodio(agente, seed, aprender=True, epsilon_guardado=None):
    game = Game001(seed=seed, episode_length=240, window=8, fee=0.02)
    obs = game.reset(seed=seed)
    recompensas = []
    while not game.done:
        if aprender:
            accion = agente.elegir(obs, tuple(obs["actions"]))
        else:
            accion = max(obs["actions"], key=lambda a: agente.q.get(
                str(obs), {}).get(a, 0.0)) if agente.q else obs["actions"][0]
            if accion not in obs["actions"]:
                accion = obs["actions"][0]
        obs2, recompensa, done, info = game.step(accion)
        if aprender:
            agente.aprender(obs, accion, recompensa, obs2, tuple(obs2["actions"]), done)
        recompensas.append(recompensa)
        obs = obs2
    return {"seed": seed, "recompensa": sum(recompensas),
            "equidad_final": game.equity(), "operaciones": len(game.closed_trades)}


def evaluar(agente, semillas):
    resultados = []
    for seed in semillas:
        game = Game001(seed=seed, episode_length=240, window=8, fee=0.02)
        obs = game.reset(seed=seed)
        while not game.done:
            accion = agente.elegir(obs, tuple(obs["actions"]))
            obs, _, done, _ = game.step(accion)
        resultados.append({"seed": seed, "equidad_final": game.equity(),
                           "operaciones": len(game.closed_trades)})
    return resultados


def baseline_aleatorio(semillas, semilla=99):
    rng = random.Random(semilla)
    resultados = []
    for seed in semillas:
        game = Game001(seed=seed, episode_length=240, window=8, fee=0.02)
        obs = game.reset(seed=seed)
        while not game.done:
            obs, _, done, _ = game.step(rng.choice(list(obs["actions"])))
        resultados.append({"seed": seed, "equidad_final": game.equity(),
                           "operaciones": len(game.closed_trades)})
    return resultados


def _media(salida):
    return sum(r["equidad_final"] for r in salida) / max(1, len(salida))


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--episodios", type=int, default=200)
    parser.add_argument("--eval-semillas", type=int, default=30)
    parser.add_argument("--salida", default=os.path.join(".runs", "game001b"))
    args = parser.parse_args(argv)
    os.makedirs(args.salida, exist_ok=True)
    agente = AgenteQ(semilla=7)
    curva = []
    inicio = time.time()
    for episodio in range(1, args.episodios + 1):
        r = _episodio(agente, 1 + (episodio % 200))
        curva.append({"episodio": episodio, "semilla": r["seed"],
                      "recompensa": r["recompensa"]})
    agente.guardar(os.path.join(args.salida, "modelo.json"))
    semillas = list(range(1000, 1000 + args.eval_semillas))
    agente.epsilon = 0.0
    evaluado = evaluar(agente, semillas)
    base = baseline_aleatorio(semillas)
    comparacion = {"episodios": args.episodios, "eval_semillas": len(semillas),
                   "media_agente": _media(evaluado), "media_baseline": _media(base),
                   "diferencia_media": _media(evaluado) - _media(base),
                   "operaciones_agente": sum(r["operaciones"] for r in evaluado),
                   "operaciones_baseline": sum(r["operaciones"] for r in base),
                   "segundos": round(time.time() - inicio, 2),
                   "sin_red": True, "sin_clave": True}
    with open(os.path.join(args.salida, "resultado.json"), "w", encoding="utf-8") as fh:
        json.dump({"comparacion": comparacion, "evaluado": evaluado,
                   "baseline": base}, fh, indent=2)
    with open(os.path.join(args.salida, "curva.jsonl"), "w", encoding="utf-8") as fh:
        for punto in curva:
            fh.write(json.dumps(punto) + "\n")
    print(json.dumps(comparacion, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
