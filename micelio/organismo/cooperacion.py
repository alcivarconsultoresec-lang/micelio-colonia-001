"""Cooperacion real entre colonias sobre cacao y cobre (FRED mensual).

Objetivo: predecir el signo del retorno del proximo mes. Se comparan en test
walk-forward, sin fuga y con separacion temporal:

- ``simple``: analogia con la representacion anterior (3 retornos previos);
- ``rica``: analogia con la representacion rica de ``representacion.py``
  (tendencia 6/18, volatilidad relativa 6/18, estacionalidad y contexto de
  precio normalizado a 36 meses);
- ``compuesta``: voto ponderado entre la analogia rica y un explicador de
  correlaciones; la mezcla se elige SOLO en validacion anterior al pliegue;
- ``azar``: moneda al aire con semilla fija (referencia teorica 50%).

Protocolo: los ultimos 120 meses se parten en 5 pliegues de 24. En cada pliegue
la analogia solo puede mirar filas ``j <= i - 12`` y el explicador solo filas
``k < i``. Los escaladores de la representacion rica se ajustan con filas
anteriores al inicio del bloque (validacion y test por separado). El test nunca
se usa para elegir nada.

Sin bot: se mide capacidad predictiva direccional, no P&L.
"""

import json
import math
import os
import time
from math import comb

import numpy as np

from ..habitat import Habitat
from ..habitat.manifiesto import Herramienta
from . import representacion

DIR = os.path.join("experimentos", "organismo", "cooperacion")

PLIEGUES = 5
MESES_PLIEGUE = 24
MESES_VALIDACION = 36
K = 10
SEPARACION = 12
MEZCLAS = (0.0, 0.25, 0.5, 0.75, 1.0)
KS_SENSIBILIDAD = (5, 10, 20, 30)
SEMILLA = 20261210

MODELOS = ("simple", "rica", "compuesta", "azar", "explicador")
CANDIDATOS = ("simple", "rica", "compuesta")


def _acierto(pred, real):
    """Acierto direccional; un 0 predicho cuenta como fallo (no como omision)."""
    if pred is None:
        return False
    valor = float(pred)
    if valor == 0.0 or math.isnan(valor):
        return False
    return bool(np.sign(valor) == np.sign(real))


def _p_binomial(k, n):
    """P-valor exacto de dos colas para una binomial(n, 0.5)."""
    if n <= 0:
        return 1.0
    denominador = float(2 ** n)
    observada = comb(n, k) / denominador
    total = 0.0
    for j in range(n + 1):
        probabilidad = comb(n, j) / denominador
        if probabilidad <= observada + 1e-12:
            total += probabilidad
    return min(1.0, total)


def _wilson(k, n, z=1.96):
    """Intervalo de confianza de Wilson al 95% para una proporcion."""
    if n <= 0:
        return 0.0, 0.0
    p = k / n
    denominador = 1.0 + z * z / n
    centro = (p + z * z / (2.0 * n)) / denominador
    margen = z * math.sqrt(p * (1.0 - p) / n + z * z / (4.0 * n * n)) / denominador
    return max(0.0, centro - margen), min(1.0, centro + margen)


def _resumen(hits):
    n = len(hits)
    aciertos = int(sum(1 for h in hits if h))
    if n == 0:
        return {"n": 0, "aciertos": 0, "acierto": 0.0,
                "wilson95": [0.0, 0.0], "p_binomial": 1.0}
    bajo, alto = _wilson(aciertos, n)
    return {"n": n, "aciertos": aciertos, "acierto": round(aciertos / n, 4),
            "wilson95": [round(bajo, 4), round(alto, 4)],
            "p_binomial": round(_p_binomial(aciertos, n), 6)}


def _comparar(nombre_a, hits_a, nombre_b, hits_b):
    """McNemar exacto (dos colas) y diferencia en puntos porcentuales."""
    aciertos_a = sum(1 for h in hits_a if h)
    aciertos_b = sum(1 for h in hits_b if h)
    solo_a = sum(1 for x, y in zip(hits_a, hits_b) if x and not y)
    solo_b = sum(1 for x, y in zip(hits_a, hits_b) if y and not x)
    p = _p_binomial(min(solo_a, solo_b), solo_a + solo_b) if solo_a + solo_b else 1.0
    return {"referencia": nombre_a, "alternativa": nombre_b,
            "delta_pp": round(100.0 * (aciertos_b - aciertos_a) / len(hits_a), 2),
            "discordantes_referencia_gana": solo_a,
            "discordantes_alternativa_gana": solo_b,
            "mcnemar_p": round(p, 6)}


def _texto_veredicto(nombre, agregado):
    mejor = max(CANDIDATOS, key=lambda modelo: agregado[modelo]["acierto"])
    datos = agregado[mejor]
    p = datos["p_binomial"]
    porcentaje = 100.0 * datos["acierto"]
    bajo, alto = datos["wilson95"]
    if datos["acierto"] > 0.5 and p < 0.05:
        return ("%s: %s SUPERA el 50%% (%.1f%%, IC95 %.1f-%.1f%%, p=%.4f); "
                "sin correccion por comparaciones multiples."
                % (nombre, mejor, porcentaje, 100.0 * bajo, 100.0 * alto, p))
    if datos["acierto"] < 0.5 and p < 0.05:
        return ("%s: %s rinde SIGNIFICATIVAMENTE POR DEBAJO del 50%% (%.1f%%, "
                "IC95 %.1f-%.1f%%, p=%.4f)."
                % (nombre, mejor, porcentaje, 100.0 * bajo, 100.0 * alto, p))
    return ("%s: NO supera el 50%% de forma significativa; mejor=%s %.1f%% "
            "(IC95 %.1f-%.1f%%, p=%.4f)."
            % (nombre, mejor, porcentaje, 100.0 * bajo, 100.0 * alto, p))


def _texto_veredicto_conjunto(agregado):
    superan = []
    for modelo in CANDIDATOS:
        datos = agregado[modelo]
        if datos["acierto"] > 0.5 and datos["p_binomial"] < 0.05:
            superan.append("%s %.1f%% (p=%.4f)" % (modelo, 100.0 * datos["acierto"],
                                                   datos["p_binomial"]))
    if superan:
        return ("Supera el 50%% sin correccion por comparaciones: " + "; ".join(superan)
                + ". Con 3 modelos x 2 activos, el umbral Bonferroni seria p<0.0083.")
    return ("NO SUPERA el 50%% de forma significativa: simple=%.1f%%, rica=%.1f%%, "
            "compuesta=%.1f%%, azar=%.1f%% (n=%d); ningun IC95 excluye 50%% y "
            "ningun p<0.05."
            % (100.0 * agregado["simple"]["acierto"],
               100.0 * agregado["rica"]["acierto"],
               100.0 * agregado["compuesta"]["acierto"],
               100.0 * agregado["azar"]["acierto"],
               agregado["simple"]["n"]))


def _evaluar_pliegue(serie, simple, rica, ini, fin, numero, indice_activo):
    """Evalua un pliegue: validacion previa para la mezcla y test a continuacion."""
    val_ini = max(ini - MESES_VALIDACION, representacion.MIN_RICO)
    if ini - val_ini < 12:
        raise ValueError("validacion insuficiente en el pliegue %d" % numero)

    media_v, desvio_v = representacion.ajustar_escalador(
        rica, representacion.MIN_RICO, val_ini)
    z_validacion = representacion.normalizar(rica, media_v, desvio_v)
    media_t, desvio_t = representacion.ajustar_escalador(
        rica, representacion.MIN_RICO, ini)
    z_test = representacion.normalizar(rica, media_t, desvio_t)

    pares = []
    aciertos_validacion = {"simple": 0, "rica": 0, "explicador": 0}
    for i in range(val_ini, ini):
        real = serie["ret"][i + 1]
        orden_simple = representacion.vecinos_ordenados(
            simple, i, minimo=10, separacion=SEPARACION)
        orden_rica = representacion.vecinos_ordenados(
            z_validacion, i, minimo=representacion.MIN_RICO, separacion=SEPARACION)
        pred_simple = representacion.prediccion_analogia(serie, orden_simple, K)
        pred_rica = representacion.prediccion_analogia(serie, orden_rica, K)
        pesos = representacion.pesos_explicador(z_validacion, serie, i)
        pred_explicador = representacion.prediccion_explicador(z_validacion, pesos, i)
        aciertos_validacion["simple"] += 1 if _acierto(pred_simple, real) else 0
        aciertos_validacion["rica"] += 1 if _acierto(pred_rica, real) else 0
        aciertos_validacion["explicador"] += 1 if _acierto(pred_explicador, real) else 0
        pares.append((np.sign(pred_rica), np.sign(pred_explicador), real))

    total_validacion = ini - val_ini
    mejor_mezcla = MEZCLAS[0]
    mejor_acierto = -1
    for mezcla in MEZCLAS:  # ante empate se conserva la mezcla mas simple (menor |m|)
        aciertos = 0
        for signo_rica, signo_explicador, real in pares:
            valor = (1.0 - mezcla) * signo_rica + mezcla * signo_explicador
            aciertos += 1 if _acierto(valor, real) else 0
        if aciertos > mejor_acierto:
            mejor_acierto = aciertos
            mejor_mezcla = mezcla

    hits = {modelo: [] for modelo in MODELOS}
    sensibilidad = {k: {"simple": [], "rica": []} for k in KS_SENSIBILIDAD}
    rng = np.random.default_rng(np.random.SeedSequence([SEMILLA, numero, indice_activo]))
    for i in range(ini, fin):
        real = serie["ret"][i + 1]
        orden_simple = representacion.vecinos_ordenados(
            simple, i, minimo=10, separacion=SEPARACION)
        orden_rica = representacion.vecinos_ordenados(
            z_test, i, minimo=representacion.MIN_RICO, separacion=SEPARACION)
        valores_simple = {k: representacion.prediccion_analogia(serie, orden_simple, k)
                          for k in KS_SENSIBILIDAD}
        valores_rica = {k: representacion.prediccion_analogia(serie, orden_rica, k)
                        for k in KS_SENSIBILIDAD}
        pesos = representacion.pesos_explicador(z_test, serie, i)
        pred_explicador = representacion.prediccion_explicador(z_test, pesos, i)
        pred_simple = valores_simple[K]
        pred_rica = valores_rica[K]
        pred_compuesta = ((1.0 - mejor_mezcla) * np.sign(pred_rica)
                          + mejor_mezcla * np.sign(pred_explicador))
        pred_azar = float(rng.integers(0, 2) * 2 - 1)
        hits["simple"].append(_acierto(pred_simple, real))
        hits["rica"].append(_acierto(pred_rica, real))
        hits["compuesta"].append(_acierto(pred_compuesta, real))
        hits["azar"].append(_acierto(pred_azar, real))
        hits["explicador"].append(_acierto(pred_explicador, real))
        for k in KS_SENSIBILIDAD:
            sensibilidad[k]["simple"].append(_acierto(valores_simple[k], real))
            sensibilidad[k]["rica"].append(_acierto(valores_rica[k], real))

    publico = {
        "pliegue": numero,
        "test": [serie["fechas"][ini + 1], serie["fechas"][fin]],
        "n": fin - ini,
        "validacion": {
            "desde": serie["fechas"][val_ini + 1],
            "hasta": serie["fechas"][ini],
            "n": total_validacion,
            "acierto": {clave: round(valor / total_validacion, 4)
                        for clave, valor in aciertos_validacion.items()},
            "mezcla_elegida": mejor_mezcla,
            "acierto_compuesta": round(mejor_acierto / total_validacion, 4),
        },
        "acierto_test": {modelo: _resumen(hits[modelo]) for modelo in MODELOS},
    }
    return {"publico": publico, "hits": hits, "sensibilidad": sensibilidad}


def _experimento_activo(nombre, serie, indice_activo):
    simple, rica = representacion.matrices(serie)
    n = len(serie["precio"])
    ultimo_pred = n - 2
    total = PLIEGUES * MESES_PLIEGUE
    primero = ultimo_pred - total + 1
    if primero <= representacion.MIN_RICO:
        raise ValueError("serie %s demasiado corta para %d pliegues" % (nombre, PLIEGUES))

    hits = {modelo: [] for modelo in MODELOS}
    sensibilidad = {k: {"simple": [], "rica": []} for k in KS_SENSIBILIDAD}
    pliegues = []
    for numero in range(PLIEGUES):
        ini = primero + numero * MESES_PLIEGUE
        fin = ini + MESES_PLIEGUE
        resultado = _evaluar_pliegue(serie, simple, rica, ini, fin, numero, indice_activo)
        pliegues.append(resultado["publico"])
        for modelo in MODELOS:
            hits[modelo].extend(resultado["hits"][modelo])
        for k in KS_SENSIBILIDAD:
            sensibilidad[k]["simple"].extend(resultado["sensibilidad"][k]["simple"])
            sensibilidad[k]["rica"].extend(resultado["sensibilidad"][k]["rica"])

    agregado = {modelo: _resumen(hits[modelo]) for modelo in MODELOS}
    comparaciones = {
        "rica_vs_simple": _comparar("simple", hits["simple"], "rica", hits["rica"]),
        "compuesta_vs_rica": _comparar("rica", hits["rica"],
                                       "compuesta", hits["compuesta"]),
    }
    sensibilidad_resumen = {
        str(k): {modelo: _resumen(sensibilidad[k][modelo])
                 for modelo in ("simple", "rica")}
        for k in KS_SENSIBILIDAD
    }
    publico = {
        "meses": n,
        "desde": serie["fechas"][0],
        "hasta": serie["fechas"][-1],
        "pliegues": pliegues,
        "agregado": agregado,
        "comparaciones": comparaciones,
        "sensibilidad_k": sensibilidad_resumen,
        "mejor": max(CANDIDATOS, key=lambda modelo: agregado[modelo]["acierto"]),
        "veredicto": _texto_veredicto(nombre, agregado),
    }
    return {"publico": publico, "hits": hits}


def ejecutar(raiz=None):
    marca = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    base = os.path.abspath(raiz or os.path.join(DIR, "EXP-COOPERACION-%s" % marca))
    os.makedirs(base, exist_ok=True)

    experimentos = {}
    descargas = 0
    for indice, nombre in enumerate(("cacao", "cobre")):
        serie = representacion.cargar_serie(nombre)
        descargas += 1 if serie["descargo"] else 0
        experimentos[nombre] = _experimento_activo(nombre, serie, indice)

    hits_conjunto = {modelo: [] for modelo in MODELOS}
    for nombre in ("cacao", "cobre"):
        for modelo in MODELOS:
            hits_conjunto[modelo].extend(experimentos[nombre]["hits"][modelo])
    agregado_conjunto = {modelo: _resumen(hits_conjunto[modelo]) for modelo in MODELOS}
    comparaciones_conjunto = {
        "rica_vs_simple": _comparar("simple", hits_conjunto["simple"],
                                    "rica", hits_conjunto["rica"]),
        "compuesta_vs_rica": _comparar("rica", hits_conjunto["rica"],
                                       "compuesta", hits_conjunto["compuesta"]),
    }
    conjunto = {
        "n": len(hits_conjunto["simple"]),
        "acierto": agregado_conjunto,
        "comparaciones": comparaciones_conjunto,
        "mejor": max(CANDIDATOS, key=lambda modelo: agregado_conjunto[modelo]["acierto"]),
        "veredicto": _texto_veredicto_conjunto(agregado_conjunto),
    }

    habitat = Habitat(os.path.join(base, "habitat"), "cooperacion-mercados")
    colonia = habitat.crear_colonia("analogista", ["analogias", "atribucion"])
    codigo = ("def main(entrada):\n"
              "    return {'colonia': 'analogista', 'representacion': 'rica',\n"
              "            'acierto': entrada.get('acierto')}\n")
    herramienta = Herramienta(
        "cooperacion-mercados", "analogia simple vs rica y compuesta con explicador",
        "analisis", codigo,
        {"entrada": {"tipo": "dict"}, "salida": {"tipo": "dict"}},
        {"origen": "organismo", "fecha": marca, "consultas_externas": descargas},
        etiquetas=["analogias", "representacion-rica"])
    habitat.registrar_herramienta(herramienta, colonia["id"])

    registro = {
        "id": os.path.basename(base),
        "fecha": marca,
        "hipotesis": ("Una representacion rica (tendencia 6/18, volatilidad relativa, "
                      "estacionalidad y contexto de precio normalizado) mejora la analogia "
                      "simple y supera el 50% en test walk-forward sin fuga."),
        "diseno": {
            "datos": ("FRED mensual PCOCOUSDM/PCOPPUSDM desde cache local; "
                      "sin descargas nuevas" if descargas == 0 else
                      "FRED mensual PCOCOUSDM/PCOPPUSDM; descargas nuevas=%d" % descargas),
            "representacion_simple": "3 retornos previos (la medicion anterior)",
            "representacion_rica": list(representacion.NOMBRES_RICOS),
            "analogia": ("k=%d vecinos, distancia euclidiana, solo filas "
                         "j <= i-%d" % (K, SEPARACION)),
            "compuesta": ("voto ponderado analogia rica + explicador de correlaciones; "
                          "mezcla elegida en validacion previa al pliegue"),
            "evaluacion": ("5 pliegues walk-forward de %d meses; test = ultimos %d meses"
                           % (MESES_PLIEGUE, PLIEGUES * MESES_PLIEGUE)),
            "validacion": ("%d meses inmediatamente anteriores a cada pliegue; "
                           "solo para elegir la mezcla" % MESES_VALIDACION),
            "separacion_temporal": SEPARACION,
            "referencia": "moneda al aire con semilla fija; 50% teorico",
            "pruebas_estadisticas": ("binomial exacta de dos colas vs 0.5 e IC95 Wilson; "
                                     "McNemar exacto entre modelos pareados"),
            "sin_fuga": ("ninguna prediccion usa datos posteriores al mes i; el test "
                         "nunca se usa para elegir k ni la mezcla"),
        },
        "resultados": {
            "cacao": experimentos["cacao"]["publico"],
            "cobre": experimentos["cobre"]["publico"],
            "conjunto": conjunto,
        },
        "veredicto": conjunto["veredicto"],
        "limitaciones": [
            "Datos mensuales: 60-120 puntos de test por activo; el intervalo de "
            "confianza es amplio y un porcentaje aislado no prueba una ventaja.",
            "El mes calendario del objetivo se conoce de antemano (no es informacion "
            "futura), pero la estacionalidad puede no ser estable.",
            "Los p-valores no estan corregidos por comparaciones multiples.",
            "La tabla de sensibilidad por k es exploratoria y no pre-registrada: "
            "con 8 celdas y 2 activos, un p<0.05 aislado no es concluyente.",
            "No se modelan costes, liquidez ni ejecucion: no es una promesa de P&L.",
        ],
    }
    with open(os.path.join(base, "resultado.json"), "w", encoding="utf-8") as fh:
        json.dump(registro, fh, indent=2, ensure_ascii=False)

    for nombre in ("cacao", "cobre"):
        t = registro["resultados"][nombre]["agregado"]
        comparaciones = registro["resultados"][nombre]["comparaciones"]
        mezclas = [pliegue["validacion"]["mezcla_elegida"]
                   for pliegue in registro["resultados"][nombre]["pliegues"]]
        print("%-6s WF %3d m: simple=%.3f rica=%.3f compuesta=%.3f azar=%.3f | "
              "rica-simple=%+.1fpp (McNemar p=%.3f) comp-rica=%+.1fpp (p=%.3f) | "
              "p_rica_vs_50=%.3f | mezclas=%s"
              % (nombre, t["simple"]["n"], t["simple"]["acierto"], t["rica"]["acierto"],
                 t["compuesta"]["acierto"], t["azar"]["acierto"],
                 comparaciones["rica_vs_simple"]["delta_pp"],
                 comparaciones["rica_vs_simple"]["mcnemar_p"],
                 comparaciones["compuesta_vs_rica"]["delta_pp"],
                 comparaciones["compuesta_vs_rica"]["mcnemar_p"],
                 t["rica"]["p_binomial"], mezclas),
              flush=True)
    t = conjunto["acierto"]
    comparaciones = conjunto["comparaciones"]
    print("GLOBAL %3d m: simple=%.3f rica=%.3f compuesta=%.3f azar=%.3f | "
          "rica-simple=%+.1fpp (p=%.3f) comp-rica=%+.1fpp (p=%.3f)"
          % (t["simple"]["n"], t["simple"]["acierto"], t["rica"]["acierto"],
             t["compuesta"]["acierto"], t["azar"]["acierto"],
             comparaciones["rica_vs_simple"]["delta_pp"],
             comparaciones["rica_vs_simple"]["mcnemar_p"],
             comparaciones["compuesta_vs_rica"]["delta_pp"],
             comparaciones["compuesta_vs_rica"]["mcnemar_p"]), flush=True)
    print(conjunto["veredicto"], flush=True)
    print("evidencia:", base, flush=True)
    return registro


if __name__ == "__main__":
    ejecutar()
