"""Robustez: varios entrenamientos con semilla distinta y evaluacion pareada."""

import argparse
import json
import os
import random

from .qlearning import AgenteQ
from .train import baseline_aleatorio, evaluar, _episodio


def _bootstrap(difs, remuestreos=4000, semilla=7):
    rng = random.Random(semilla)
    medias = sorted(sum(rng.choice(difs) for _ in difs) / len(difs) for _ in range(remuestreos))
    return medias[int(0.025 * len(medias))], medias[int(0.975 * len(medias)) - 1]


def ejecutar(entrenamientos=5, episodios=200, eval_semillas=30, salida=".runs/game001b-robustez"):
    os.makedirs(salida, exist_ok=True)
    semillas_eval = list(range(1000, 1000 + eval_semillas))
    base = baseline_aleatorio(semillas_eval)
    por_modelo = []
    for semilla in range(1, entrenamientos + 1):
        agente = AgenteQ(semilla=semilla)
        for episodio in range(1, episodios + 1):
            _episodio(agente, 1 + (episodio % 200))
        agente.epsilon = 0.0
        medido = evaluar(agente, semillas_eval)
        difs = [a["equidad_final"] - b["equidad_final"] for a, b in zip(medido, base)]
        media = sum(difs) / len(difs)
        por_modelo.append({"semilla": semilla, "diferencia_media": media})
    difs_todas = [m["diferencia_media"] for m in por_modelo]
    media_global = sum(difs_todas) / len(difs_todas)
    baja, alta = _bootstrap(difs_todas)
    resultado = {"entrenamientos": entrenamientos, "episodios": episodios,
                 "eval_semillas": eval_semillas, "por_modelo": por_modelo,
                 "media_global": media_global, "ic95_entre_modelos": [baja, alta],
                 "positivos": sum(1 for d in difs_todas if d > 0),
                 "sin_red": True, "sin_clave": True}
    with open(os.path.join(salida, "robustez.json"), "w", encoding="utf-8") as fh:
        json.dump(resultado, fh, indent=2)
    print(json.dumps(resultado, ensure_ascii=False), flush=True)
    return resultado


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--entrenamientos", type=int, default=5)
    parser.add_argument("--episodios", type=int, default=200)
    parser.add_argument("--eval-semillas", type=int, default=30)
    parser.add_argument("--salida", default=".runs/game001b-robustez")
    args = parser.parse_args()
    ejecutar(args.entrenamientos, args.episodios, args.eval_semillas, args.salida)
