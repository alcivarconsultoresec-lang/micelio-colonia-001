"""Segunda fuente independiente: macro (dolar, petroleo, real brasileno).

Colonia A: analogia de precio (solo pasado).
Colonia B: regla macro con series FRED independientes del precio del cacao/cobre
(indice del dolar, Brent, BRL/USD). Serie mensual alineada; sin fuga.
Compuesta: voto de ambas. Se compara tambien con azar. Objetivo: comprobar si una
fuente realmente distinta aporta error independiente (lo que fallo en precio solo).
"""

import json
import os
import time
import urllib.request

import numpy as np

DIR = os.path.join("experimentos", "organismo", "datos")
FRED = {"usd": "DTWEXBGS", "brent": "DCOILBRENTEU", "brl": "DEXBZUS"}
UA = {"User-Agent": "Mozilla/5.0"}


def _fred(nombre):
    os.makedirs(DIR, exist_ok=True)
    ruta = os.path.join(DIR, nombre + ".csv")
    if not os.path.exists(ruta):
        url = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=" + FRED[nombre]
        with open(ruta, "wb") as fh:
            fh.write(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40).read())
    fechas, valores = [], {}
    for linea in open(ruta, encoding="utf-8"):
        p = linea.strip().split(",")
        if len(p) == 2 and p[0][:4].isdigit():
            try:
                fechas.append(p[0]) ; valores[p[0]] = float(p[1])
            except ValueError:
                continue
    return fechas, valores


def _mensual(serie):
    """Ultimo valor de cada mes (FRED diario -> mensual)."""
    por_mes = {}
    fechas, valores = serie
    for f in fechas:
        if f in valores: por_mes[f[:7]] = valores[f]
    meses = sorted(por_mes)
    return meses, np.array([por_mes[m] for m in meses])


def _cambios(arr, meses, corte):
    return np.array([np.nan if i < 1 else arr[i] / arr[i - 1] - 1 for i in range(len(arr))])


def evaluar(desde_idx, hasta_idx, mercado_precio, macro):
    aciertos = {"precio": 0, "macro": 0, "compuesta": 0, "azar": 0}
    n = 0
    for i in range(max(desde_idx, 2), hasta_idx - 1):
        real = mercado_precio["ret"][i + 1]
        if real == 0:
            continue
        # colonia A: momentum del mes anterior
        a = np.sign(mercado_precio["ret"][i])
        # colonia B: regla macro: dolar fuerte sugiere presion a la baja en commodities
        b = -np.sign(macro["usd_cambio"][i]) if not np.isnan(macro["usd_cambio"][i]) else 0
        comp = np.sign(a + b) if (a + b) != 0 else a  # empate: prevalece precio
        n += 1
        aciertos["precio"] += int(a == np.sign(real))
        aciertos["macro"] += int(b == np.sign(real))
        aciertos["compuesta"] += int(comp == np.sign(real))
        aciertos["azar"] += int(np.random.default_rng(i).choice([-1, 1]) == np.sign(real))
    import math
    salida = {"n": n, **{k: round(v / n, 4) if n else 0.0 for k, v in aciertos.items()}}
    for clave in ("precio", "macro", "compuesta"):
        p = aciertos[clave] / n if n else 0.5
        salida[clave + "_p"] = round(1 - 0.5 * (1 + math.erf((p - 0.5) / (0.5 * math.sqrt(1 / n)))) if n else 1.0, 6)
    return salida


def ejecutar():
    from ..commodities.aprendizaje import descargar
    base = os.path.join("experimentos", "organismo", "EXP-MACRO-%s" % time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()))
    os.makedirs(base, exist_ok=True)
    resultados = {}
    for nombre in ("cacao", "cobre"):
        s = descargar(nombre)
        ret = np.diff(np.log(s["precio"]), prepend=np.log(s["precio"][0]))
        macro = {}
        for clave in ("usd", "brent", "brl"):
            _, arr = _mensual(_fred(clave))
            macro[clave + "_cambio"] = np.array([np.nan if i < 1 else arr[i] / arr[i - 1] - 1 for i in range(len(arr))])
        largo = min(len(ret), len(macro["usd_cambio"]))
        # alinear por extremo (ambas series terminan en el ultimo dato disponible)
        mercado = {"ret": ret[-largo:]}
        macro_alineada = {k: v[-largo:] for k, v in macro.items()}
        resultados[nombre] = evaluar(2, largo, mercado, macro_alineada)
        print(nombre, resultados[nombre], flush=True)
    registro = {"id": os.path.basename(base), "resultados": resultados,
                "tipo": "macro como segunda fuente independiente"}
    with open(os.path.join(base, "resultado.json"), "w", encoding="utf-8") as fh:
        json.dump(registro, fh, indent=2, ensure_ascii=False)
    print("evidencia:", base, flush=True)
    return registro


if __name__ == "__main__":
    ejecutar()

