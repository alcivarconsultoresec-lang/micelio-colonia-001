"""Datos reales de tick (Dukascopy, gratis) agregados a velas de 1 minuto.

Yahoo devolvió velas planas en este entorno (OHLC idéntico), inservibles para
scalping. Dukascopy entrega ticks reales comprimidos (0,00001 de precisión para
EURUSD): de ellos se derivan apertura, máximo, mínimo, cierre y spread medio.

Formato de cada registro (20 bytes, big endian): tiempo_ms_desde_hora, ask, bid,
volumen_ask, volumen_bid. Precio = valor / 100000 para pares con 5 decimales.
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
DIAS_POR_DEFECTO = ("2025-11-03", "2025-11-04", "2025-11-05", "2025-11-06", "2025-11-07")
ESCALA = 100000.0


def _ruta_ticks(simbolo, dia):
    os.makedirs(DIR, exist_ok=True)
    return os.path.join(DIR, "%s_%s_ticks.csv" % (simbolo, dia))


def _ruta_barras(simbolo, dias):
    os.makedirs(DIR, exist_ok=True)
    huella = "%s_%s_%s" % (simbolo, dias[0], dias[-1])
    return os.path.join(DIR, "%s_m1.csv" % huella)


def _descargar_hora(simbolo, fecha, hora, reintentos=3):
    url = ("https://datafeed.dukascopy.com/datafeed/%s/%04d/%02d/%02d/%02dh_ticks.bi5"
           % (simbolo, fecha.year, fecha.month - 1, fecha.day, hora))
    for intento in range(reintentos):
        try:
            peticion = urllib.request.Request(url, headers=UA)
            crudo = lzma.decompress(urllib.request.urlopen(peticion, timeout=40).read())
            return crudo
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return b""
            time.sleep(1.5 * (intento + 1))
        except Exception:
            time.sleep(1.5 * (intento + 1))
    return b""


def descargar_ticks(simbolo, dias=DIAS_POR_DEFECTO):
    """Descarga los ticks de cada día y los guarda en CSV (con caché)."""
    for dia in dias:
        ruta = _ruta_ticks(simbolo, dia)
        if os.path.exists(ruta):
            continue
        fecha = datetime.datetime.fromisoformat(dia).replace(tzinfo=datetime.timezone.utc)
        filas = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
            crudos = list(pool.map(lambda h: _descargar_hora(simbolo, fecha, h),
                                   range(24)))
        for hora, crudo in enumerate(crudos):
            for indice in range(0, len(crudo) - 19, 20):
                milisegundos, ask, bid, _, _ = struct.unpack(">3i2f", crudo[indice:indice + 20])
                sello = int(fecha.timestamp() * 1000) + hora * 3600000 + milisegundos
                filas.append((sello, ask / ESCALA, bid / ESCALA))
        with open(ruta, "w", newline="", encoding="utf-8") as handle:
            escritor = csv.writer(handle)
            for fila in filas:
                escritor.writerow(fila)
    return [_ruta_ticks(simbolo, dia) for dia in dias]


def barras_1m(simbolo, dias=DIAS_POR_DEFECTO):
    """Agrega ticks a velas de 1 minuto. Devuelve arrays y spread medio en pips."""
    ruta = _ruta_barras(simbolo, dias)
    if not os.path.exists(ruta):
        archivos = descargar_ticks(simbolo, dias)
        filas = []
        for archivo in archivos:
            with open(archivo, "r", encoding="utf-8") as handle:
                for linea in handle:
                    sello, ask, bid = linea.strip().split(",")
                    filas.append((int(sello), float(ask), float(bid)))
        filas.sort(key=lambda f: f[0])
        velas = {}
        for sello, ask, bid in filas:
            minuto = sello - (sello % 60000)
            medio = (ask + bid) / 2.0
            if minuto not in velas:
                velas[minuto] = [medio, medio, medio, medio, ask - bid, 1]
            else:
                v = velas[minuto]
                v[1] = max(v[1], medio)
                v[2] = min(v[2], medio)
                v[3] = medio
                v[4] += ask - bid
                v[5] += 1
        with open(ruta, "w", newline="", encoding="utf-8") as handle:
            escritor = csv.writer(handle)
            escritor.writerow(["ts", "open", "high", "low", "close", "spread", "ticks"])
            for minuto in sorted(velas):
                v = velas[minuto]
                escritor.writerow([minuto // 1000, "%.6f" % v[0], "%.6f" % v[1],
                                   "%.6f" % v[2], "%.6f" % v[3],
                                   "%.6f" % (v[4] / v[5]), v[5]])
    datos = np.genfromtxt(ruta, delimiter=",", names=True)
    salida = {nombre: np.asarray(datos[nombre], dtype=float)
              for nombre in ("ts", "open", "high", "low", "close", "spread", "ticks")}
    salida["ts"] = salida["ts"].astype(np.int64)
    return salida


def horas_utc(ts):
    return ((ts // 3600) % 24).astype(int)


def cargar(simbolo="EURUSD", dias=DIAS_POR_DEFECTO):
    return barras_1m(simbolo, dias)


if __name__ == "__main__":  # pragma: no cover
    for simbolo in ("EURUSD", "GBPUSD"):
        datos = cargar(simbolo)
        spread_pips = float(np.mean(datos["spread"]) / 0.0001)
        print("%-8s velas=%d | desde=%s | spread medio=%.2f pips" % (
            simbolo, len(datos["close"]),
            time.strftime("%Y-%m-%d", time.gmtime(int(datos["ts"][0]))), spread_pips))
