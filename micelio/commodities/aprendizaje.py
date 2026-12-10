"""MICELIO aprende y evoluciona con datos de cacao y cobre (sin bot, sin P&L).

Serie mensual real (FRED). Cada regla predice el signo del proximo mes a partir de
momentum, volatilidad y nivel. Se evalua walk-forward contra referencias
obligatorias: paseo aleatorio (predice 0) y tendencia (predice el ultimo signo).
"""

import json
import os
import time
import urllib.request

import numpy as np

DIR = os.path.join("experimentos", "commodities", "datos")
SERIES = {"cacao": "PCOCOUSDM", "cobre": "PCOPPUSDM"}
UA = {"User-Agent": "Mozilla/5.0"}


def descargar(nombre):
    os.makedirs(DIR, exist_ok=True)
    ruta = os.path.join(DIR, "%s.csv" % nombre)
    if not os.path.exists(ruta):
        url = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=%s" % SERIES[nombre]
        r = urllib.request.Request(url, headers=UA)
        with open(ruta, "wb") as fh:
            fh.write(urllib.request.urlopen(r, timeout=40).read())
    fechas, precios = [], []
    with open(ruta, "r", encoding="utf-8") as fh:
        for linea in fh:
            partes = linea.strip().split(",")
            if len(partes) == 2:
                try:
                    fechas.append(partes[0]); precios.append(float(partes[1]))
                except ValueError:
                    continue
    precio = np.array(precios)
    retorno = np.diff(np.log(precio), prepend=np.log(precio[0]))
    return {"fechas": fechas, "precio": precio, "retorno": retorno}


def rasgos(serie, genoma, i):
    precio, retorno = serie["precio"], serie["retorno"]
    w, umbral, vol_max = genoma["ventana"], genoma["umbral"], genoma["vol_max"]
    if i - w < 1:
        return 0.0
    mom = (precio[i] - precio[i - w]) / precio[i - w]
    vol = np.std(retorno[i - 6:i]) if i >= 7 else 0.0
    if vol > vol_max or abs(mom) < umbral:
        return 0.0
    return float(np.sign(mom)) * genoma["apuesta"]


def evaluar(serie, genoma, desde, hasta):
    aciertos = total = 0
    error = 0.0
    for i in range(max(desde, 7), hasta - 1):
        pred = rasgos(serie, genoma, i)
        real = serie["retorno"][i + 1]
        if pred == 0.0:
            continue
        total += 1
        aciertos += 1 if np.sign(pred) == np.sign(real) else 0
        error += abs(pred - real)
    if total == 0:
        return {"n": 0, "acierto": 0.0, "mae": 0.0, "fit": -1e9}
    acierto = aciertos / total
    mae = error / total
    return {"n": total, "acierto": round(acierto, 4), "mae": round(mae, 6),
            "fit": round(acierto * 100 - mae * 1000, 3)}


def aptitud(serie, genoma, desde, hasta, minimo=20):
    m = evaluar(serie, genoma, desde, hasta)
    return (m["fit"] if m["n"] >= minimo else -1e9), m


def aleatorio(rng):
    return {"ventana": int(rng.choice([3, 6, 9, 12, 18])),
            "umbral": float(rng.uniform(0.005, 0.05)),
            "vol_max": float(rng.uniform(0.02, 0.12)),
            "apuesta": float(rng.uniform(0.2, 1.0))}


def mutar(g, rng):
    n = dict(g)
    if rng.random() < 0.7: n["ventana"] = int(rng.choice([3, 6, 9, 12, 18]))
    if rng.random() < 0.7: n["umbral"] = float(np.clip(g["umbral"] + rng.normal(0, 0.01), 0.002, 0.08))
    if rng.random() < 0.7: n["vol_max"] = float(np.clip(g["vol_max"] + rng.normal(0, 0.01), 0.01, 0.2))
    if rng.random() < 0.5: n["apuesta"] = float(np.clip(g["apuesta"] + rng.normal(0, 0.2), 0.1, 1.0))
    return n


def evolucionar(serie, desde, hasta, semilla=7, poblacion=24, generaciones=12, elite=4):
    rng = np.random.default_rng(semilla)
    individuos = [aleatorio(rng) for _ in range(poblacion)]
    for _ in range(generaciones):
        puntuados = [(aptitud(serie, g, desde, hasta)[0], g) for g in individuos]
        puntuados.sort(key=lambda p: p[0], reverse=True)
        mejores = puntuados[:elite]
        nueva = [g for _, g in mejores]
        while len(nueva) < poblacion:
            nueva.append(mutar(mejores[int(rng.integers(0, elite))][1], rng))
        individuos = nueva
    puntuados = [(aptitud(serie, g, desde, hasta)[0], g) for g in individuos]
    puntuados.sort(key=lambda p: p[0], reverse=True)
    return puntuados[0][1]


def referencia(serie, desde, hasta):
    """Paseo aleatorio (predice 0) y tendencia (signo del mes anterior)."""
    errores, aciertos, n = [], 0, 0
    for i in range(max(desde, 7), hasta - 1):
        real = serie["retorno"][i + 1]
        errores.append(abs(real))
        pred = float(np.sign(serie["retorno"][i]))
        if pred != 0:
            n += 1
            aciertos += 1 if pred == np.sign(real) else 0
    return {"paseo_mae": round(float(np.mean(errores)), 6),
            "tendencia_n": n,
            "tendencia_acierto": round(aciertos / n, 4) if n else 0.0}


def ejecutar():
    marca = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    base = os.path.join("experimentos", "commodities", "EXP-APRENDIZAJE-%s" % marca)
    os.makedirs(base, exist_ok=True)
    registros = {}
    for nombre in SERIES:
        serie = descargar(nombre)
        n = len(serie["precio"])
        bloque = n // 6
        pliegues = []
        for k in range(4):
            test_ini = n - (4 - k) * bloque
            test_fin = min(test_ini + bloque, n)
            genoma = evolucionar(serie, max(0, test_ini - 4 * bloque), test_ini,
                                 semilla=17 + k)
            evaluacion = evaluar(serie, genoma, test_ini, test_fin)
            pliegues.append({"pliegue": k, "genoma": genoma,
                             "test": [int(test_ini), int(test_fin)],
                             "resultado": evaluacion})
        holdout_ini = n - bloque
        genoma_final = evolucionar(serie, 0, holdout_ini, semilla=99)
        holdout = evaluar(serie, genoma_final, holdout_ini, n)
        ref = referencia(serie, holdout_ini, n)
        total_aciertos = sum(p["resultado"]["acierto"] * p["resultado"]["n"] for p in pliegues)
        total_n = sum(p["resultado"]["n"] for p in pliegues)
        registros[nombre] = {
            "meses": int(n), "desde": serie["fechas"][0], "hasta": serie["fechas"][-1],
            "pliegues": pliegues, "holdout": {"genoma": genoma_final, "resultado": holdout,
                                              "referencias": ref},
            "walk_forward": {"acierto_global": round(total_aciertos / total_n, 4) if total_n else 0.0,
                             "operaciones": int(total_n)},
        }
        print("%-6s meses=%d | WF acierto=%.3f n=%d | holdout acierto=%.3f n=%d | tendencia=%.3f | paseo MAE=%.4f" % (
            nombre, n, registros[nombre]["walk_forward"]["acierto_global"], total_n,
            holdout["acierto"], holdout["n"], ref["tendencia_acierto"], ref["paseo_mae"]), flush=True)
    registro = {
        "id": os.path.basename(base), "fecha": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "hipotesis": ("Reglas evolucionadas con el pasado superan en acierto direccional en el "
                      "futuro a paseo aleatorio y tendencia, en cacao y cobre."),
        "diseno": {"datos": "FRED mensual real", "seleccion": "solo entrenamiento",
                   "evaluacion": "4 ventanas walk-forward + holdout final",
                   "referencias": ["paseo aleatorio (0)", "tendencia mes anterior"]},
        "resultados": registros,
    }
    with open(os.path.join(base, "resultado.json"), "w", encoding="utf-8") as fh:
        json.dump(registro, fh, indent=2, ensure_ascii=False)
    print("evidencia:", base, flush=True)
    return registro


if __name__ == "__main__":
    ejecutar()
