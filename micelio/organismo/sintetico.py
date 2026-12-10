"""Cooperacion en escenario sintetico: mecanismo, no mercado.

Tres colonias observan la misma direccion con ruido independiente (~60% cada una).
El voto mayoritario es mejor que cualquier colonia sola si los errores son
independientes. Sirve para probar el MECANISMO de composicion, no habilidad real.
"""

import json
import os
import time

import numpy as np


def prueba(n=4000, semilla=7, ruido=1.6):
    rng = np.random.default_rng(semilla)
    direccion = rng.choice([-1, 1], size=n)
    senales = [direccion + rng.normal(0, ruido, n) for _ in range(3)]
    aciertos = {"colonia_1": 0, "colonia_2": 0, "colonia_3": 0, "compuesta": 0, "azar": 0}
    for i in range(n):
        votos = [int(np.sign(s[i])) for s in senales]
        aciertos["colonia_1"] += int(votos[0] == direccion[i])
        aciertos["colonia_2"] += int(votos[1] == direccion[i])
        aciertos["colonia_3"] += int(votos[2] == direccion[i])
        aciertos["compuesta"] += int(int(np.sign(sum(votos))) == direccion[i])
        aciertos["azar"] += int(rng.choice([-1, 1]) == direccion[i])
    return {k: round(v / n, 4) for k, v in aciertos.items()}


def ejecutar():
    base = os.path.join("experimentos", "organismo",
                        "EXP-SINTETICO-%s" % time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()))
    os.makedirs(base, exist_ok=True)
    r = prueba()
    mejor_individual = max(r["colonia_1"], r["colonia_2"], r["colonia_3"])
    registro = {"id": os.path.basename(base),
                "tipo": "escenario sintetico (mecanismo, no mercado)",
                "resultado": r,
                "veredicto": ("composicion_aporta" if r["compuesta"] > mejor_individual
                              else "composicion_no_aporta"),
                "control": "voto mayoritario de 3 senales independientes"}
    with open(os.path.join(base, "resultado.json"), "w", encoding="utf-8") as fh:
        json.dump(registro, fh, indent=2, ensure_ascii=False)
    print(json.dumps(r, ensure_ascii=False), flush=True)
    print("veredicto:", registro["veredicto"], flush=True)
    return registro


if __name__ == "__main__":
    ejecutar()
