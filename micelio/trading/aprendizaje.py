"""Aprendizaje sobre histórico real: walk-forward de reglas de 60 segundos.

- Datos: velas de 1 minuto (Dukascopy, BID) de meses de histórico.
- Cada operación dura 1 vela (60 s): entrada en apertura t+1, salida al cierre
  t+1 o stop/objetivo dentro de esa vela (si ambos, stop: conservador).
- Costes: spread medio por hora medido en ticks reales + comisión fija.
- Entrenamiento por ventanas: se aprende con el pasado y se evalúa en el futuro
  inmediato (walk-forward), varias ventanas. Un holdout final nunca se toca
  durante la evolución.
"""

import json
import os
import time

import numpy as np
import pandas as pd

from . import historico

PIP = 0.0001
COMISION_PIPS = 0.3
VENTANAS_MOM = (3, 5, 10, 20, 30, 60)
RAPIDAS = (5, 9, 13, 21)
LENTAS = (21, 34, 55, 89)


def preparar(datos, perfil_spread):
    cierre = pd.Series(datos["close"])
    alto = pd.Series(datos["high"])
    bajo = pd.Series(datos["low"])
    rasgos = {}
    for ventana in VENTANAS_MOM:
        rasgos["mom%d" % ventana] = ((cierre - cierre.shift(ventana)) / PIP).to_numpy()
    for periodo in RAPIDAS + LENTAS:
        rasgos["ema%d" % periodo] = cierre.ewm(span=periodo, adjust=False).mean().to_numpy()
    verdadero = (pd.concat([alto, cierre.shift(1)], axis=1).max(axis=1)
                 - pd.concat([bajo, cierre.shift(1)], axis=1).min(axis=1))
    rasgos["atr"] = verdadero.rolling(14).mean().to_numpy()
    horas = ((datos["ts"] // 3600) % 24).astype(int)
    rasgos["hora"] = horas
    rasgos["spread"] = np.array([perfil_spread.get(int(h), 0.6) for h in horas])
    rasgos["n"] = len(cierre)
    return rasgos


def genoma_aleatorio(rng):
    return {
        "ventana_mom": int(rng.choice(VENTANAS_MOM)),
        "umbral_pips": float(round(rng.uniform(0.5, 6.0), 2)),
        "ema_rapida": int(rng.choice(RAPIDAS)),
        "ema_lenta": int(rng.choice(LENTAS)),
        "atr_min": float(round(rng.uniform(0.0, 0.8), 2)),
        "atr_max": float(round(rng.uniform(0.8, 3.0), 2)),
        "sl_pips": float(round(rng.uniform(3.0, 20.0), 1)),
        "tp_pips": float(round(rng.uniform(3.0, 20.0), 1)),
        "horas": sorted(int(h) for h in rng.choice(24, size=int(rng.integers(8, 17)),
                                                   replace=False)),
        "direccion": str(rng.choice(["both", "long", "short"])),
    }


def mutar(genoma, rng, tasa=0.5):
    nuevo = dict(genoma)
    if rng.random() < tasa:
        nuevo["ventana_mom"] = int(rng.choice(VENTANAS_MOM))
    if rng.random() < tasa:
        nuevo["umbral_pips"] = float(np.clip(genoma["umbral_pips"] + rng.normal(0, 0.6), 0.2, 10))
    if rng.random() < tasa:
        nuevo["ema_rapida"] = int(rng.choice(RAPIDAS))
        nuevo["ema_lenta"] = int(rng.choice(LENTAS))
        if nuevo["ema_rapida"] >= nuevo["ema_lenta"]:
            nuevo["ema_rapida"], nuevo["ema_lenta"] = 5, 21
    if rng.random() < tasa:
        nuevo["atr_min"] = float(np.clip(genoma["atr_min"] + rng.normal(0, 0.2), 0, 2))
        nuevo["atr_max"] = float(np.clip(max(genoma["atr_max"], nuevo["atr_min"] + 0.2), 0.5, 5))
    if rng.random() < tasa:
        nuevo["sl_pips"] = float(np.clip(genoma["sl_pips"] + rng.normal(0, 2), 3, 20))
        nuevo["tp_pips"] = float(np.clip(genoma["tp_pips"] + rng.normal(0, 2), 3, 20))
    if rng.random() < tasa:
        horas = set(genoma["horas"])
        for _ in range(int(rng.integers(1, 4))):
            hora = int(rng.integers(0, 24))
            if hora in horas and len(horas) > 4:
                horas.discard(hora)
            else:
                horas.add(hora)
        nuevo["horas"] = sorted(horas)
    if rng.random() < 0.2:
        nuevo["direccion"] = str(rng.choice(["both", "long", "short"]))
    return nuevo


def _mascaras(datos, rasgos, genoma, desde=0, hasta=None):
    n = rasgos["n"]
    hasta = n if hasta is None else hasta
    momento = rasgos["mom%d" % genoma["ventana_mom"]]
    rapida = rasgos["ema%d" % genoma["ema_rapida"]]
    lenta = rasgos["ema%d" % genoma["ema_lenta"]]
    atr = np.nan_to_num(rasgos["atr"], nan=0.0)
    sesion = np.isin(rasgos["hora"], genoma["horas"])
    filtro = (atr >= genoma["atr_min"]) & (atr <= genoma["atr_max"])
    valido = np.zeros(n, dtype=bool)
    valido[desde:hasta] = True
    largo = (momento > genoma["umbral_pips"]) & (rapida > lenta) & filtro & sesion & valido
    corto = (momento < -genoma["umbral_pips"]) & (rapida < lenta) & filtro & sesion & valido
    if genoma["direccion"] == "long":
        corto[:] = False
    elif genoma["direccion"] == "short":
        largo[:] = False
    return largo, corto


def simular(datos, rasgos, genoma, desde=0, hasta=None):
    largo, corto = _mascaras(datos, rasgos, genoma, desde, hasta)
    indices = np.flatnonzero(largo | corto)
    n = rasgos["n"]
    indices = indices[indices + 1 < n]
    if len(indices) == 0:
        return np.array([]), np.array([])
    es_largo = largo[indices]
    apertura = datos["open"][indices + 1]
    alto = datos["high"][indices + 1]
    bajo = datos["low"][indices + 1]
    cierre = datos["close"][indices + 1]
    coste = rasgos["spread"][indices + 1] + COMISION_PIPS
    stop = np.where(es_largo, apertura - genoma["sl_pips"] * PIP,
                    apertura + genoma["sl_pips"] * PIP)
    objetivo = np.where(es_largo, apertura + genoma["tp_pips"] * PIP,
                        apertura - genoma["tp_pips"] * PIP)
    toca_stop = np.where(es_largo, bajo <= stop, alto >= stop)
    toca_objetivo = np.where(es_largo, alto >= objetivo, bajo <= objetivo)
    salida = np.where(toca_stop, stop, np.where(toca_objetivo, objetivo, cierre))
    pips = np.where(es_largo, (salida - apertura), (apertura - salida)) / PIP - coste
    return pips, indices


def metricas(pips):
    if len(pips) == 0:
        return {"operaciones": 0, "pips_netos": 0.0, "factor_beneficio": 0.0,
                "tasa_acierto": 0.0, "media_pips": 0.0, "max_caida_pips": 0.0}
    ganancias = float(pips[pips > 0].sum())
    perdidas = float(-pips[pips < 0].sum())
    curva = np.cumsum(pips)
    caida = float(np.max(np.maximum.accumulate(curva) - curva)) if len(curva) else 0.0
    return {"operaciones": int(len(pips)),
            "pips_netos": round(float(pips.sum()), 2),
            "factor_beneficio": round(ganancias / perdidas, 3) if perdidas > 0 else 999.0,
            "tasa_acierto": round(float((pips > 0).mean()), 4),
            "media_pips": round(float(pips.mean()), 3),
            "max_caida_pips": round(caida, 2)}


def aptitud(pips, minimo=40):
    m = metricas(pips)
    if m["operaciones"] < minimo:
        return -1e9, m
    return m["pips_netos"] - 0.3 * m["max_caida_pips"], m


def evolucionar(datos, rasgos, desde, hasta, semilla=7, poblacion=28, generaciones=14,
                elite=5, minimo=40):
    rng = np.random.default_rng(semilla)
    individuos = [genoma_aleatorio(rng) for _ in range(poblacion)]
    historial = []
    for generacion in range(1, generaciones + 1):
        puntuados = []
        for genoma in individuos:
            pips, _ = simular(datos, rasgos, genoma, desde, hasta)
            puntuados.append((aptitud(pips, minimo)[0], genoma))
        puntuados.sort(key=lambda par: par[0], reverse=True)
        mejores = puntuados[:elite]
        historial.append({"generacion": generacion,
                          "mejor_aptitud": round(float(mejores[0][0]), 2)})
        nueva = [g for _, g in mejores]
        while len(nueva) < poblacion:
            padre = mejores[int(rng.integers(0, len(mejores)))][1]
            nueva.append(mutar(padre, rng))
        individuos = nueva
    puntuados = []
    for genoma in individuos:
        pips, _ = simular(datos, rasgos, genoma, desde, hasta)
        puntuados.append((aptitud(pips, minimo)[0], genoma))
    puntuados.sort(key=lambda par: par[0], reverse=True)
    return puntuados[0][1], historial


def control_aleatorio(datos, rasgos, test_desde, test_hasta, numero, semilla=11):
    rng = np.random.default_rng(semilla)
    candidatas = np.arange(max(test_desde, 1), min(test_hasta, rasgos["n"] - 2))
    if len(candidatas) == 0 or numero <= 0:
        return metricas(np.array([]))
    elegidas = rng.choice(candidatas, size=min(numero, len(candidatas)), replace=False)
    apertura = datos["open"][elegidas + 1]
    cierre = datos["close"][elegidas + 1]
    largo = rng.integers(0, 2, size=len(elegidas)).astype(bool)
    coste = rasgos["spread"][elegidas + 1] + COMISION_PIPS
    pips = np.where(largo, cierre - apertura, apertura - cierre) / PIP - coste
    return metricas(pips)


def ejecutar(simbolos=("EURUSD", "GBPUSD"), desde="2025-05-01", hasta="2025-10-31",
             folds=4, raiz=None, poblacion=28, generaciones=14):
    marca = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    base = os.path.abspath(raiz or os.path.join("experimentos", "trading",
                                                "EXP-APRENDIZAJE-%s" % marca))
    os.makedirs(base, exist_ok=True)
    resultados = {}
    for simbolo in simbolos:
        datos = historico.cargar(simbolo, desde, hasta)
        perfil = historico.perfil_spread(simbolo)
        rasgos = preparar(datos, perfil)
        n = rasgos["n"]
        if n < 30000:
            resultados[simbolo] = {"error": "historico insuficiente", "velas": int(n)}
            continue
        bloque_test = n // (folds + 2)
        pliegues = []
        for pliegue in range(folds):
            test_desde = n - (folds - pliegue) * bloque_test
            test_hasta = test_desde + bloque_test
            entreno_desde = max(0, test_desde - 6 * bloque_test)
            genoma, historial = evolucionar(datos, rasgos, entreno_desde, test_desde,
                                            semilla=17 + pliegue, poblacion=poblacion,
                                            generaciones=generaciones)
            pips_train, _ = simular(datos, rasgos, genoma, entreno_desde, test_desde)
            pips_test, _ = simular(datos, rasgos, genoma, test_desde, test_hasta)
            pliegues.append({
                "pliegue": pliegue,
                "entreno_barras": [int(entreno_desde), int(test_desde)],
                "test_barras": [int(test_desde), int(test_hasta)],
                "genoma": genoma, "historial": historial,
                "entreno": metricas(pips_train), "test": metricas(pips_test),
                "control": control_aleatorio(datos, rasgos, test_desde, test_hasta,
                                             metricas(pips_test)["operaciones"]),
            })
        # holdout final: nunca usado en evolucion
        holdout_desde = n - bloque_test
        genoma_final, historial_final = evolucionar(datos, rasgos, 0, holdout_desde,
                                                    semilla=99, poblacion=poblacion,
                                                    generaciones=generaciones)
        pips_holdout, _ = simular(datos, rasgos, genoma_final, holdout_desde, n)
        resultados[simbolo] = {
            "velas": int(n),
            "desde": int(datos["ts"][0]), "hasta": int(datos["ts"][-1]),
            "spread_medio_pips": round(float(np.mean(rasgos["spread"])), 3),
            "pliegues": pliegues,
            "holdout": {"barras": [int(holdout_desde), int(n)],
                        "genoma": genoma_final, "historial": historial_final,
                        "metricas": metricas(pips_holdout)},
        }
        pips_todos = np.concatenate([np.array([p["test"]["pips_netos"]]) for p in pliegues])
        ganadores = sum(1 for p in pliegues if p["test"]["pips_netos"] > p["control"]["pips_netos"])
        resultados[simbolo]["resumen_walk_forward"] = {
            "pliegues": len(pliegues),
            "pips_test_total": round(float(sum(p["test"]["pips_netos"] for p in pliegues)), 2),
            "pliegues_mejoran_control": ganadores,
            "media_factor_beneficio": round(float(np.mean([p["test"]["factor_beneficio"] for p in pliegues])), 3),
            "operaciones_test": int(sum(p["test"]["operaciones"] for p in pliegues)),
        }
        resultados[simbolo]["holdout"]["mejora_control"] = bool(
            resultados[simbolo]["holdout"]["metricas"]["pips_netos"] > 0)
    registro = {
        "id": "EXP-APRENDIZAJE-%s" % marca,
        "fecha": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "hipotesis": ("Reglas de 60 segundos evolucionadas con meses de historico "
                      "conservan ventaja en el futuro inmediato (walk-forward) y en un "
                      "holdout nunca visto, despues de costes reales de spread."),
        "diseno": {"datos": "Dukascopy BID 1 minuto", "desde": desde, "hasta": hasta,
                   "operacion": "1 vela (60 s)", "comision_pips": COMISION_PIPS,
                   "validacion": "walk-forward + holdout final",
                   "seleccion": "solo entrenamiento"},
        "resultados": resultados,
    }
    with open(os.path.join(base, "resultado.json"), "w", encoding="utf-8") as handle:
        json.dump(registro, handle, indent=2, ensure_ascii=False)
    print("aprendizaje: evidencia en %s" % base, flush=True)
    for simbolo, d in resultados.items():
        if "error" in d:
            print("  %-8s error: %s" % (simbolo, d["error"]))
            continue
        residuo = d["resumen_walk_forward"]
        print("  %-8s velas=%d spread=%.2f | WF: %d pliegues, pips=%+.1f, "
              "mejoran control=%d/%d, ops=%d | holdout pips=%+.1f PF=%.2f" % (
                  simbolo, d["velas"], d["spread_medio_pips"], residuo["pliegues"],
                  residuo["pips_test_total"], residuo["pliegues_mejoran_control"],
                  residuo["pliegues"], residuo["operaciones_test"],
                  d["holdout"]["metricas"]["pips_netos"],
                  d["holdout"]["metricas"]["factor_beneficio"]), flush=True)
    return registro


def main(argv=None):
    ejecutar()
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
