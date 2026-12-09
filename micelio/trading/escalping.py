"""Scalping de 60 segundos: simulador honesto y bucle auto-evolutivo de reglas.

Reglas del simulador (pre-registradas, sin lookahead):

- Señal calculada con velas cerradas hasta t (inclusive).
- Entrada en la apertura de t+1, con medio spread en contra.
- Posición dura **exactamente una vela** (60 s): se cierra al cierre de t+1.
- Stop y objetivo se comprueban con el rango de t+1; si ambos se tocan en la
  misma vela, se asume el stop (conservador).
- Costes: spread medio en pips + comisión equivalente por operación.

El bucle evolutivo busca reglas de entrada (momentum, tendencia, volatilidad,
sesión). Se selecciona solo con el tramo de entrenamiento; el test se usa una vez
para decidir si la ventaja sobrevive. Si no sobrevive, el veredicto es negativo.
"""

import json
import os
import random
import time

import numpy as np

from . import velas

PIP = 0.0001
SPREAD_PIPS = 1.0
COMISION_PIPS = 0.5
SL_MIN, SL_MAX = 3.0, 20.0
TP_MIN, TP_MAX = 3.0, 20.0


def _ema(valores, periodo):
    alfa = 2.0 / (periodo + 1.0)
    salida = np.empty_like(valores)
    salida[0] = valores[0]
    for i in range(1, len(valores)):
        salida[i] = alfa * valores[i] + (1 - alfa) * salida[i - 1]
    return salida


def _atr(alto, bajo, cierre, periodo=14):
    rango = np.maximum(alto[1:], cierre[:-1]) - np.minimum(bajo[1:], cierre[:-1])
    salida = np.full(len(cierre), np.nan)
    if len(rango) >= periodo:
        salida[periodo:] = np.convolve(rango, np.ones(periodo) / periodo, mode="valid")[:len(cierre) - periodo]
    return salida


def genoma_aleatorio(rng):
    return {
        "ventana_mom": int(rng.choice([3, 5, 10, 20, 30, 60])),
        "umbral_pips": float(round(rng.uniform(0.5, 6.0), 2)),
        "ema_rapida": int(rng.choice([5, 9, 13, 21])),
        "ema_lenta": int(rng.choice([21, 34, 55, 89])),
        "atr_min": float(round(rng.uniform(0.0, 0.8), 2)),
        "atr_max": float(round(rng.uniform(0.8, 3.0), 2)),
        "sl_pips": float(round(rng.uniform(SL_MIN, SL_MAX), 1)),
        "tp_pips": float(round(rng.uniform(TP_MIN, TP_MAX), 1)),
        "horas": sorted(int(h) for h in rng.choice(24, size=int(rng.integers(8, 17)), replace=False)),
        "direccion": str(rng.choice(["both", "long", "short"])),
    }


def mutar(genoma, rng, tasa=0.5):
    nuevo = dict(genoma)
    if rng.random() < tasa:
        nuevo["ventana_mom"] = int(max(2, genoma["ventana_mom"] + rng.choice([-3, -1, 1, 2, 5])))
    if rng.random() < tasa:
        nuevo["umbral_pips"] = float(np.clip(genoma["umbral_pips"] + rng.normal(0, 0.6), 0.2, 10))
    if rng.random() < tasa:
        nuevo["ema_rapida"] = int(rng.choice([5, 9, 13, 21]))
        nuevo["ema_lenta"] = int(rng.choice([21, 34, 55, 89]))
        if nuevo["ema_rapida"] >= nuevo["ema_lenta"]:
            nuevo["ema_rapida"], nuevo["ema_lenta"] = 5, 21
    if rng.random() < tasa:
        nuevo["atr_min"] = float(np.clip(genoma["atr_min"] + rng.normal(0, 0.2), 0, 2))
        nuevo["atr_max"] = float(np.clip(max(genoma["atr_max"], nuevo["atr_min"] + 0.2), 0.5, 5))
    if rng.random() < tasa:
        nuevo["sl_pips"] = float(np.clip(genoma["sl_pips"] + rng.normal(0, 2), SL_MIN, SL_MAX))
        nuevo["tp_pips"] = float(np.clip(genoma["tp_pips"] + rng.normal(0, 2), TP_MIN, TP_MAX))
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
    return {k: (float(v) if isinstance(v, (int, float, np.floating)) and k not in
                ("ventana_mom", "ema_rapida", "ema_lenta") else v)
            for k, v in nuevo.items()}


def _senal(genoma, datos):
    cierre = datos["close"]
    alto = datos["high"]
    bajo = datos["low"]
    momento = np.full(len(cierre), np.nan)
    ventana = genoma["ventana_mom"]
    if len(cierre) > ventana:
        momento[ventana:] = (cierre[ventana:] - cierre[:-ventana]) / PIP
    rapida = _ema(cierre, genoma["ema_rapida"])
    lenta = _ema(cierre, genoma["ema_lenta"])
    atr = _atr(alto, bajo, cierre)
    hora = velas.horas_utc(datos["ts"])
    sesion = np.isin(hora, genoma["horas"])
    vol = np.nan_to_num(atr, nan=0.0)
    filtro_vol = (vol >= genoma["atr_min"]) & (vol <= genoma["atr_max"])
    largo = (momento > genoma["umbral_pips"]) & (rapida > lenta) & filtro_vol & sesion
    corto = (momento < -genoma["umbral_pips"]) & (rapida < lenta) & filtro_vol & sesion
    if genoma["direccion"] == "long":
        corto[:] = False
    elif genoma["direccion"] == "short":
        largo[:] = False
    return largo, corto


def simular(datos, genoma, spread=SPREAD_PIPS, comision=COMISION_PIPS):
    """Devuelve operaciones (entrada t+1, salida al cierre de t+1) y métricas."""
    largo, corto = _senal(genoma, datos)
    n = len(datos["close"])
    operaciones = []
    coste = spread + comision
    for indice in np.flatnonzero(largo | corto):
        if indice + 1 >= n:
            continue
        es_largo = bool(largo[indice])
        entrada = datos["open"][indice + 1]
        alto = datos["high"][indice + 1]
        bajo = datos["low"][indice + 1]
        cierre = datos["close"][indice + 1]
        if es_largo:
            stop = entrada - genoma["sl_pips"] * PIP
            objetivo = entrada + genoma["tp_pips"] * PIP
            toca_stop = bajo <= stop
            toca_objetivo = alto >= objetivo
            if toca_stop:  # conservador: si ambos, stop primero
                salida, motivo = stop, "stop"
            elif toca_objetivo:
                salida, motivo = objetivo, "objetivo"
            else:
                salida, motivo = cierre, "tiempo"
            pips = (salida - entrada) / PIP - coste
        else:
            stop = entrada + genoma["sl_pips"] * PIP
            objetivo = entrada - genoma["tp_pips"] * PIP
            toca_stop = alto >= stop
            toca_objetivo = bajo <= objetivo
            if toca_stop:
                salida, motivo = stop, "stop"
            elif toca_objetivo:
                salida, motivo = objetivo, "objetivo"
            else:
                salida, motivo = cierre, "tiempo"
            pips = (entrada - salida) / PIP - coste
        operaciones.append({"indice": int(indice + 1), "lado": "long" if es_largo else "short",
                            "pips": float(pips), "motivo": motivo})
    return operaciones


def metricas(operaciones):
    if not operaciones:
        return {"operaciones": 0, "pips_netos": 0.0, "factor_beneficio": 0.0,
                "tasa_acierto": 0.0, "media_pips": 0.0, "max_caida_pips": 0.0,
                "expectativa": 0.0}
    pips = np.array([o["pips"] for o in operaciones])
    ganancias = pips[pips > 0].sum()
    perdidas = -pips[pips < 0].sum()
    curva = np.cumsum(pips)
    pico = np.maximum.accumulate(curva)
    caida = float(np.max(pico - curva)) if len(curva) else 0.0
    return {
        "operaciones": int(len(pips)),
        "pips_netos": round(float(pips.sum()), 3),
        "factor_beneficio": round(float(ganancias / perdidas), 3) if perdidas > 0 else 999.0,
        "tasa_acierto": round(float((pips > 0).mean()), 4),
        "media_pips": round(float(pips.mean()), 4),
        "max_caida_pips": round(caida, 3),
        "expectativa": round(float(pips.mean()), 4),
    }


def aptitud(datos, genoma, minimo_operaciones=40):
    """Fitness en entrenamiento: pips netos penalizados por pocas operaciones."""
    operaciones = simular(datos, genoma)
    m = metricas(operaciones)
    if m["operaciones"] < minimo_operaciones:
        return -1e9, m
    penalizacion = 0.5 * m["max_caida_pips"]
    return m["pips_netos"] - penalizacion, m


def evolucionar(datos_entreno, semilla=7, poblacion=36, generaciones=18,
                elite=6, minimo_operaciones=40):
    rng = np.random.default_rng(semilla)
    individuos = [genoma_aleatorio(rng) for _ in range(poblacion)]
    historial = []
    for generacion in range(1, generaciones + 1):
        puntuados = [(aptitud(datos_entreno, g, minimo_operaciones)[0], g) for g in individuos]
        puntuados.sort(key=lambda par: par[0], reverse=True)
        mejores = puntuados[:elite]
        historial.append({"generacion": generacion,
                          "mejor_aptitud": round(float(mejores[0][0]), 3),
                          "mejor_operaciones": aptitud(datos_entreno, mejores[0][1],
                                                       minimo_operaciones)[1]})
        nueva = [g for _, g in mejores]
        while len(nueva) < poblacion:
            padre = mejores[int(rng.integers(0, len(mejores)))][1]
            nueva.append(mutar(padre, rng))
        individuos = nueva
    puntuados = [(aptitud(datos_entreno, g, minimo_operaciones)[0], g) for g in individuos]
    puntuados.sort(key=lambda par: par[0], reverse=True)
    return puntuados[0][1], historial


def control_aleatorio(datos, numero, semilla=11):
    """Control: mismo número de entradas, barras y direcciones al azar, mismos costes."""
    rng = np.random.default_rng(semilla)
    n = len(datos["close"])
    candidatas = np.arange(50, n - 2)
    elegidas = rng.choice(candidatas, size=min(numero, len(candidatas)), replace=False)
    operaciones = []
    coste = SPREAD_PIPS + COMISION_PIPS
    for indice in elegidas:
        es_largo = bool(rng.integers(0, 2))
        entrada = datos["open"][indice + 1]
        cierre = datos["close"][indice + 1]
        pips = ((cierre - entrada) if es_largo else (entrada - cierre)) / PIP - coste
        operaciones.append({"indice": int(indice + 1), "lado": "long" if es_largo else "short",
                            "pips": float(pips), "motivo": "tiempo"})
    return operaciones


def evaluar_en(datos, genoma):
    return metricas(simular(datos, genoma))


def particion(datos, fraccion_entreno=0.7):
    corte = int(len(datos["close"]) * fraccion_entreno)
    tramos = {}
    for clave in ("ts", "open", "high", "low", "close", "spread", "ticks"):
        tramos["entreno" + clave] = datos[clave][:corte]
        tramos["test" + clave] = datos[clave][corte:]
    entreno = {k.replace("entreno", ""): v for k, v in tramos.items() if k.startswith("entreno")}
    test = {k.replace("test", ""): v for k, v in tramos.items() if k.startswith("test")}
    return entreno, test


def ejecutar(simbolos=("EURUSD", "GBPUSD"), raiz=None):
    marca = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    base = os.path.abspath(raiz or os.path.join("experimentos", "trading",
                                                "EXP-SCALPING-%s" % marca))
    os.makedirs(base, exist_ok=True)
    resultados = {}
    for simbolo in simbolos:
        datos = velas.cargar(simbolo)
        # spread real medido en los ticks, no un supuesto
        global SPREAD_PIPS
        if "spread" in datos and len(datos["spread"]):
            SPREAD_PIPS = round(float(np.mean(datos["spread"]) / PIP), 3)
        if len(datos["close"]) < 2000:
            resultados[simbolo] = {"error": "pocas velas", "velas": int(len(datos["close"]))}
            continue
        entreno, test = particion(datos)
        genoma, historial = evolucionar(entreno)
        m_entreno = evaluar_en(entreno, genoma)
        operaciones_test = simular(test, genoma)
        m_test = metricas(operaciones_test)
        control = metricas(control_aleatorio(test, m_test["operaciones"]))
        sesgo = metricas(control_aleatorio(test, m_test["operaciones"], semilla=99))
        resultados[simbolo] = {
            "velas": int(len(datos["close"])),
            "desde": int(datos["ts"][0]), "hasta": int(datos["ts"][-1]),
            "genoma": genoma, "historial": historial,
            "spread_pips": SPREAD_PIPS,
            "entreno": m_entreno, "test": m_test,
            "control_aleatorio": control, "control_aleatorio_2": sesgo,
            "operaciones_test": len(operaciones_test),
        }
    registro = {
        "id": "EXP-SCALPING-%s" % marca,
        "fecha": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "hipotesis": ("Con reglas de entrada de 60 segundos evolucionadas solo en el "
                      "tramo de entrenamiento, el tramo de test conserva una ventaja "
                      "frente al control aleatorio despues de costes."),
        "diseno": {"operacion": "1 vela (60 s)", "entrada": "apertura t+1",
                   "salida": "cierre t+1 o stop/objetivo", "spread_pips": SPREAD_PIPS,
                   "comision_pips": COMISION_PIPS, "sin_lookahead": True,
                   "particion": "70% entreno / 30% test",
                   "seleccion": "solo con entreno; test usado una vez"},
        "resultados": resultados,
    }
    with open(os.path.join(base, "resultado.json"), "w", encoding="utf-8") as handle:
        json.dump(registro, handle, indent=2, ensure_ascii=False)
    print("escalping: %d simbolos · evidencia: %s" % (len(resultados), base), flush=True)
    for simbolo, d in resultados.items():
        if "error" in d:
            print("  %-10s error: %s" % (simbolo, d["error"]))
            continue
        print("  %-10s velas=%d | entreno ops=%d pips=%.1f PF=%.2f | test ops=%d pips=%.1f "
              "PF=%.2f | control pips=%.1f" % (
                  simbolo, d["velas"], d["entreno"]["operaciones"], d["entreno"]["pips_netos"],
                  d["entreno"]["factor_beneficio"], d["test"]["operaciones"],
                  d["test"]["pips_netos"], d["test"]["factor_beneficio"],
                  d["control_aleatorio"]["pips_netos"]), flush=True)
    return registro


def main(argv=None):
    ejecutar()
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
