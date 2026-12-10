"""Evaluate a trained Q model against a random baseline with paired bootstrap."""

import argparse
import json
import random

from .qlearning import AgenteQ
from .train import baseline_aleatorio, evaluar


def _bootstrap(diferencias, remuestreos=4000, semilla=7):
    rng = random.Random(semilla)
    medias = []
    for _ in range(remuestreos):
        medias.append(sum(rng.choice(diferencias) for _ in diferencias) / len(diferencias))
    medias.sort()
    return medias[int(0.025 * len(medias))], medias[int(0.975 * len(medias)) - 1]


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--modelo", required=True)
    parser.add_argument("--semillas", type=int, default=30)
    args = parser.parse_args(argv)
    agente = AgenteQ.cargar(args.modelo)
    agente.epsilon = 0.0
    semillas = list(range(1000, 1000 + args.semillas))
    evaluado = evaluar(agente, semillas)
    base = baseline_aleatorio(semillas)
    difs = [a["equidad_final"] - b["equidad_final"] for a, b in zip(evaluado, base)]
    media = sum(difs) / len(difs)
    baja, alta = _bootstrap(difs)
    salida = {"n": len(difs), "diferencia_media": media,
              "ic95": [baja, alta], "significativa": baja > 0,
              "operaciones_agente": sum(r["operaciones"] for r in evaluado),
              "operaciones_baseline": sum(r["operaciones"] for r in base),
              "sin_red": True, "sin_clave": True}
    print(json.dumps(salida, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
