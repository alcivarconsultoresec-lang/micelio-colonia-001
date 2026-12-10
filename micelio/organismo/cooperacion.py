"""Cooperación real entre colonias sobre cacao y cobre (FRED mensual).

Tarea: predecir el signo del próximo mes. Colonias:
- analogista: vecinos históricos más parecidos (últimos 3 retornos + volatilidad).
- explicador: peso de cada condición según su correlación histórica con el retorno
  siguiente (solo con el pasado).
- compuesta: mezcla analogía + explicación, con peso elegido en entrenamiento.

Comparación honesta: analogía sola, explicación sola, compuesta y azar (predice 0).
Sin bot: se mide capacidad explicativa/predictiva, no P&L.
"""

import json
import os
import time

import numpy as np

from ..commodities.aprendizaje import descargar
from ..habitat import Habitat
from ..habitat.manifiesto import Herramienta

DIR = os.path.join("experimentos", "organismo", "cooperacion")


def _serie(nombre):
    d = descargar(nombre)
    precio = d["precio"]
    ret = np.diff(np.log(precio), prepend=np.log(precio[0]))
    return {"precio": precio, "ret": ret, "fechas": d["fechas"]}


def _features(s, i):
    return np.array([s["ret"][i - 1], s["ret"][i - 2], s["ret"][i - 3],
                     np.std(s["ret"][i - 6:i])])


def _analogia(s, i, k=10):
    if i < 40:
        return 0.0
    consulta = _features(s, i)
    distancias = []
    for j in range(10, i - 12):  # solo pasado y con separación
        if j < 4:
            continue
        dj = float(np.linalg.norm(consulta[:3] - _features(s, j)[:3]))
        distancias.append((dj, j))
    if not distancias:
        return 0.0
    vecinos = sorted(distancias)[:k]
    return float(np.mean([s["ret"][j + 1] for _, j in vecinos]))


def _explicador(s, desde, hasta):
    """Pesos de momentum por correlación con el retorno siguiente (solo pasado)."""
    if hasta - desde < 24:
        return np.array([0.0, 0.0, 0.0])
    x = np.array([[s["ret"][i - 1], s["ret"][i - 2], s["ret"][i - 3]]
                  for i in range(desde, hasta)])
    y = np.array([s["ret"][i + 1] for i in range(desde, hasta)])
    pesos = []
    for columna in range(3):
        if np.std(x[:, columna]) > 0:
            pesos.append(float(np.corrcoef(x[:, columna], y)[0, 1]))
        else:
            pesos.append(0.0)
    return np.nan_to_num(np.array(pesos))


def _explicacion(s, i, pesos):
    if i < 4:
        return 0.0
    return float(np.dot(pesos, [s["ret"][i - 1], s["ret"][i - 2], s["ret"][i - 3]]))


def _evaluar(s, desde, hasta, mezcla):
    aciertos = {"analogia": 0, "explicacion": 0, "compuesta": 0, "azar": 0}
    errores = {k: 0.0 for k in aciertos}
    n = 0
    for i in range(max(desde, 60), hasta - 1):
        real = s["ret"][i + 1]
        pesos = _explicador(s, max(0, i - 120), i)
        pred = {"analogia": _analogia(s, i),
                "explicacion": _explicacion(s, i, pesos),
                "azar": 0.0}
        pred["compuesta"] = (1 - mezcla) * np.sign(pred["analogia"]) + mezcla * pred["explicacion"]
        if np.sign(real) == 0:
            continue
        n += 1
        for clave, valor in pred.items():
            aciertos[clave] += 1 if np.sign(valor) == np.sign(real) else 0
            errores[clave] += abs(valor - real)
    return {"n": n,
            **{k: round(aciertos[k] / n, 4) if n else 0.0 for k in aciertos},
            **{"mae_" + k: round(errores[k] / n, 6) if n else 0.0 for k in errores}}


def ejecutar(raiz=None):
    marca = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    base = os.path.abspath(raiz or os.path.join(DIR, "EXP-COOPERACION-%s" % marca))
    os.makedirs(base, exist_ok=True)
    habitat = Habitat(os.path.join(base, "habitat"), "cooperacion-mercados")
    colonia = habitat.crear_colonia("analogista", ["analogias", "atribucion"])
    resultados = {}
    for nombre in ("cacao", "cobre"):
        s = _serie(nombre)
        corte = len(s["ret"]) - 60  # ultimos 5 anos como test
        mejor = None
        for mezcla in (0.0, 0.2, 0.35, 0.5, 0.7, 1.0):
            m = _evaluar(s, corte - 120, corte, mezcla)
            if mejor is None or m["compuesta"] > mejor[1]["compuesta"]:
                mejor = (mezcla, m)
        mezcla, entreno = mejor
        test = _evaluar(s, corte, len(s["ret"]), mezcla)
        resultados[nombre] = {"meses": len(s["ret"]),
                              "mezcla_elegida": mezcla,
                              "entreno": entreno, "test": test,
                              "fechas": [s["fechas"][0], s["fechas"][-1]]}
    codigo = "def main(entrada):\n    return {'colonia': 'analogista'}\n"
    herramienta = Herramienta("cooperacion-mercados", "analogia + explicacion compuestas",
                              "analisis", codigo,
                              {"entrada": {"tipo": "dict"}, "salida": {"tipo": "dict"}},
                              {"origen": "organismo", "fecha": marca,
                               "consultas_externas": 0}, etiquetas=["analogias"])
    habitat.registrar_herramienta(herramienta, colonia["id"])
    registro = {"id": os.path.basename(base), "fecha": marca,
                "hipotesis": "La mezcla analogia+explicacion supera a cada colonia sola en test.",
                "resultados": resultados}
    with open(os.path.join(base, "resultado.json"), "w", encoding="utf-8") as fh:
        json.dump(registro, fh, indent=2, ensure_ascii=False)
    for nombre, d in resultados.items():
        t = d["test"]
        print("%-6s test: analogia=%.3f explicacion=%.3f compuesta=%.3f azar=%.3f (n=%d)" % (
            nombre, t["analogia"], t["explicacion"], t["compuesta"], t["azar"], t["n"]), flush=True)
    print("evidencia:", base, flush=True)
    return registro


if __name__ == "__main__":
    ejecutar()
