"""Representacion rica y honesta de una serie mensual de precios.

Sustituye la representacion anterior de 3 retornos por rasgos que describen el
estado del mercado en el mes ``i`` mirando SOLO hacia atras:

- regimen de tendencia: medias moviles de 6 y 18 meses (log MA6/MA18 y precio
  sobre cada media);
- volatilidad relativa: desvio de 6 meses dividido por el desvio de 18 meses;
- estacionalidad: mes calendario del objetivo en seno/coseno. El calendario del
  mes siguiente se conoce de antemano; no es informacion futura;
- contexto de precio normalizado: z-score del log-precio contra 36 meses.

La fila ``i`` de cualquier matriz usa datos ``<= i``. El escalado (media y
desvio) se ajusta solo con filas anteriores al corte que recibe cada pliegue,
nunca con el bloque de test. ``MIN_RICO`` es la primera fila con ventana de 36
meses completa; las anteriores quedan en NaN y no se usan como vecinas.
"""

import math
import os
import re

import numpy as np

from ..commodities import aprendizaje

MIN_RICO = 35                 # primera fila con 36 meses de historia
VENTANA_CONTEXTO = 36         # meses del z-score de precio
VENTANA_TENDENCIA_CORTA = 6
VENTANA_TENDENCIA_LARGA = 18

NOMBRES_RICOS = (
    "tendencia_6_18",
    "precio_sobre_ma6",
    "precio_sobre_ma18",
    "vol_relativa_6_18",
    "contexto_precio_36",
    "estacional_sin",
    "estacional_cos",
)

_RE_FECHA = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def cargar_serie(nombre):
    """Carga la serie mensual real desde la cache de FRED, sin inventar datos.

    Se vuelve a leer el CSV porque ``aprendizaje.descargar`` agrega la cabecera a
    la lista de fechas y deja las fechas desalineadas un lugar. Aqui se exige
    fecha valida y precio numerico en la misma linea, de modo que fechas y
    precios quedan alineados por construccion.
    """
    ruta = os.path.join(aprendizaje.DIR, "%s.csv" % nombre)
    descargo = not os.path.exists(ruta)
    aprendizaje.descargar(nombre)  # asegura el CSV en cache (descarga solo si falta)
    fechas, precios = [], []
    with open(ruta, "r", encoding="utf-8") as fh:
        for linea in fh:
            partes = linea.strip().split(",")
            if len(partes) != 2:
                continue
            fecha = partes[0].strip()
            if not _RE_FECHA.match(fecha):
                continue
            try:
                precio = float(partes[1])
            except ValueError:
                continue
            fechas.append(fecha)
            precios.append(precio)
    if len(precios) < 120:
        raise ValueError("serie %s demasiado corta: %d meses" % (nombre, len(precios)))
    precio = np.asarray(precios, dtype=float)
    if np.any(precio <= 0):
        raise ValueError("serie %s con precios no positivos" % nombre)
    ret = np.diff(np.log(precio), prepend=np.log(precio[0]))
    meses = np.array([int(f[5:7]) for f in fechas], dtype=int)
    return {"nombre": nombre, "precio": precio, "ret": ret,
            "fechas": fechas, "meses": meses, "descargo": descargo}


def rasgos_ricos(serie, i):
    """Vector de rasgos ricos en el mes ``i``; ``None`` si falta historia."""
    precio = serie["precio"]
    ret = serie["ret"]
    meses = serie["meses"]
    if i < MIN_RICO or i >= len(precio):
        return None
    p = float(precio[i])
    ma6 = float(np.mean(precio[i - VENTANA_TENDENCIA_CORTA + 1:i + 1]))
    ma18 = float(np.mean(precio[i - VENTANA_TENDENCIA_LARGA + 1:i + 1]))
    if p <= 0 or ma6 <= 0 or ma18 <= 0:
        return None
    tendencia = math.log(ma6 / ma18)
    sobre_ma6 = math.log(p / ma6)
    sobre_ma18 = math.log(p / ma18)
    vol6 = float(np.std(ret[i - VENTANA_TENDENCIA_CORTA + 1:i + 1]))
    vol18 = float(np.std(ret[i - VENTANA_TENDENCIA_LARGA + 1:i + 1]))
    vol_rel = vol6 / vol18 if vol18 > 1e-12 else 1.0
    vol_rel = float(min(max(vol_rel, 0.0), 5.0))
    ventana = np.log(precio[i - VENTANA_CONTEXTO + 1:i + 1])
    desvio = float(np.std(ventana))
    contexto = 0.0 if desvio <= 1e-12 else (math.log(p) - float(np.mean(ventana))) / desvio
    contexto = float(min(max(contexto, -3.0), 3.0))
    mes = int(meses[i + 1]) if i + 1 < len(meses) else int(meses[i])
    angulo = 2.0 * math.pi * (mes - 1) / 12.0
    return np.array([tendencia, sobre_ma6, sobre_ma18, vol_rel, contexto,
                     math.sin(angulo), math.cos(angulo)], dtype=float)


def matrices(serie):
    """Matrices completas de rasgos simples (3 retornos) y ricos.

    Las filas iniciales sin historia quedan en NaN (ricas) o en cero (simples);
    el experimento empieza mucho despues, asi que no se usan como vecinas.
    """
    n = len(serie["precio"])
    simple = np.zeros((n, 3), dtype=float)
    rica = np.full((n, len(NOMBRES_RICOS)), np.nan, dtype=float)
    for i in range(3, n):
        simple[i] = (serie["ret"][i - 1], serie["ret"][i - 2], serie["ret"][i - 3])
    for i in range(MIN_RICO, n):
        fila = rasgos_ricos(serie, i)
        if fila is not None:
            rica[i] = fila
    return simple, rica


def ajustar_escalador(matriz, desde, hasta):
    """Media y desvio por columna con filas ``[desde, hasta)`` (solo pasado)."""
    bloque = matriz[max(desde, 0):hasta]
    bloque = bloque[~np.isnan(bloque).any(axis=1)]
    if len(bloque) == 0:
        return np.zeros(matriz.shape[1]), np.ones(matriz.shape[1])
    media = bloque.mean(axis=0)
    desvio = bloque.std(axis=0)
    desvio = np.where(desvio < 1e-9, 1.0, desvio)
    return media, desvio


def normalizar(matriz, media, desvio):
    """Estandariza y recorta a +-4 para que un mes extremo no domine distancias."""
    z = (matriz - media) / desvio
    return np.clip(z, -4.0, 4.0)


def vecinos_ordenados(z, i, minimo=MIN_RICO, separacion=12):
    """Indices de filas historicas ordenadas por distancia a la fila ``i``.

    Solo considera ``j <= i - separacion`` (separacion temporal) y ``j >=
    minimo``. Devuelve un arreglo vacio si la fila ``i`` no tiene historia.
    """
    if np.isnan(z[i]).any():
        return np.array([], dtype=int)
    fin = i - separacion
    if fin <= minimo:
        return np.array([], dtype=int)
    bloque = z[minimo:fin]
    diferencia = bloque - z[i]
    distancia2 = np.einsum("ij,ij->i", diferencia, diferencia)
    distancia2 = np.where(np.isnan(distancia2), np.inf, distancia2)
    orden = np.argsort(distancia2, kind="stable")
    return minimo + orden


def prediccion_analogia(serie, vecinos, k):
    """Media del retorno siguiente de los ``k`` vecinos mas cercanos."""
    if len(vecinos) == 0:
        return 0.0
    elegidos = vecinos[:min(int(k), len(vecinos))]
    return float(np.mean(serie["ret"][elegidos + 1]))


def pesos_explicador(z, serie, i, ventana=120, minimo=24):
    """Pesos por correlacion de cada rasgo con el retorno siguiente.

    Usa solo filas ``k < i`` y objetivos ``ret[k+1]`` con ``k+1 <= i``; no hay
    fuga. Devuelve ``None`` si no hay historia suficiente.
    """
    desde = max(MIN_RICO, i - ventana)
    if i - desde < minimo:
        return None
    x = z[desde:i]
    y = serie["ret"][desde + 1:i + 1]
    valido = ~np.isnan(x).any(axis=1)
    x = x[valido]
    y = y[valido]
    if len(y) < minimo:
        return None
    pesos = np.zeros(x.shape[1], dtype=float)
    for columna in range(x.shape[1]):
        if float(np.std(x[:, columna])) > 1e-12:
            pesos[columna] = float(np.corrcoef(x[:, columna], y)[0, 1])
    return np.nan_to_num(pesos, nan=0.0, posinf=0.0, neginf=0.0)


def prediccion_explicador(z, pesos, i):
    """Valor escalar del explicador para la fila ``i``."""
    if pesos is None or np.isnan(z[i]).any():
        return 0.0
    return float(np.dot(pesos, z[i]))
