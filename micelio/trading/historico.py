"""Histórico real de velas de 1 minuto desde Dukascopy (BID, sin clave).

Formato de cada día: 1440 registros de 24 bytes (big endian):
tiempo_minuto, apertura, cierre, mínimo, máximo (enteros escalados) y volumen.

Se cachea un CSV por día para no depender de la red al repetir experimentos.
"""

import concurrent.futures
import csv
import datetime
import lzma
import os
import struct
import time
import urllib.request

import numpy as np

DIR = os.path.join("experimentos", "trading", "datos")
UA = {"User-Agent": "Mozilla/5.0", "Referer": "https://www.dukascopy.com/"}
ESCALA = 100000.0


def fechas_habiles(desde, hasta):
    salida = []
    actual = datetime.date.fromisoformat(desde)
    fin = datetime.date.fromisoformat(hasta)
    while actual <= fin:
        if actual.weekday() < 5:
            salida.append(actual.isoformat())
        actual += datetime.timedelta(days=1)
    return salida


def _ruta_dia(simbolo, dia):
    os.makedirs(DIR, exist_ok=True)
    return os.path.join(DIR, "%s_%s_velas.csv" % (simbolo, dia))


def _descargar_dia(simbolo, dia, reintentos=4):
    fecha = datetime.datetime.fromisoformat(dia)
    url = ("https://datafeed.dukascopy.com/datafeed/%s/%04d/%02d/%02d/"
           "BID_candles_min_1.bi5" % (simbolo, fecha.year, fecha.month - 1, fecha.day))
    for intento in range(reintentos):
        try:
            peticion = urllib.request.Request(url, headers=UA)
            crudo = lzma.decompress(urllib.request.urlopen(peticion, timeout=40).read())
            return crudo
        except Exception:
            time.sleep(2.0 * (intento + 1))
    return b""


def descargar_dias(simbolo, dias, trabajadores=8):
    faltan = [dia for dia in dias if not os.path.exists(_ruta_dia(simbolo, dia))]
    if not faltan:
        return len(dias)

    def tarea(dia):
        crudo = _descargar_dia(simbolo, dia)
        filas = []
        base = int(datetime.datetime.fromisoformat(dia).replace(
            tzinfo=datetime.timezone.utc).timestamp())
        for indice in range(0, len(crudo) - 23, 24):
            minuto, apertura, cierre, minimo, maximo, volumen = struct.unpack(
                ">5if", crudo[indice:indice + 24])
            sello = base + int(minuto) * 60
            filas.append((sello, apertura / ESCALA, maximo / ESCALA, minimo / ESCALA,
                          cierre / ESCALA, round(float(volumen), 2)))
        with open(_ruta_dia(simbolo, dia), "w", newline="", encoding="utf-8") as handle:
            escritor = csv.writer(handle)
            escritor.writerow(["ts", "open", "high", "low", "close", "volume"])
            escritor.writerows(filas)
        return dia

    with concurrent.futures.ThreadPoolExecutor(max_workers=trabajadores) as pool:
        resultados = list(pool.map(tarea, faltan))
    return len([r for r in resultados if r])


def barras(simbolo, dias):
    descargar_dias(simbolo, dias)
    filas = []
    for dia in dias:
        ruta = _ruta_dia(simbolo, dia)
        if not os.path.exists(ruta):
            continue
        with open(ruta, "r", encoding="utf-8") as handle:
            siguiente = False
            for linea in handle:
                if not siguiente:
                    siguiente = True
                    continue
                partes = linea.strip().split(",")
                if len(partes) == 6:
                    filas.append(tuple(float(p) for p in partes))
    arreglo = np.array(filas, dtype=float)
    return {
        "ts": arreglo[:, 0].astype(np.int64), "open": arreglo[:, 1],
        "high": arreglo[:, 2], "low": arreglo[:, 3], "close": arreglo[:, 4],
        "volume": arreglo[:, 5],
    }


def perfil_spread(simbolo="EURUSD"):
    """Spread medio por hora del día, medido en ticks reales ya descargados."""
    import glob
    patrones = os.path.join(DIR, "%s_*_ticks.csv" % simbolo)
    acumulado = {}
    for ruta in glob.glob(patrones):
        with open(ruta, "r", encoding="utf-8") as handle:
            for linea in handle:
                try:
                    sello, ask, bid = linea.strip().split(",")
                    hora = (int(sello) // 3600000) % 24
                    acumulado.setdefault(hora, []).append(float(ask) - float(bid))
                except ValueError:
                    continue
    perfil = {hora: float(np.mean(valores) / 0.0001)
              for hora, valores in acumulado.items() if valores}
    return perfil or {hora: 0.6 for hora in range(24)}


def cargar(simbolo, desde="2025-05-01", hasta="2025-10-31"):
    dias = fechas_habiles(desde, hasta)
    datos = barras(simbolo, dias)
    datos["desde"], datos["hasta"] = desde, hasta
    return datos
