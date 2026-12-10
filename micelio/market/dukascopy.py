"""Datos reales Bid/Ask desde la API pública de Dukascopy (sin clave).

Formato: archivos horarios .bi5 comprimidos con LZMA; registros de 20 bytes
(tiempo_ms, ask, bid, vol_ask, vol_bid) con precio escalado 1e5 para pares de
5 decimales.
"""

import datetime
import lzma
import struct
import urllib.request

UA = {"User-Agent": "Mozilla/5.0", "Referer": "https://www.dukascopy.com/"}
ESCALA = 100000.0


def _url(simbolo, fecha, hora):
    return ("https://datafeed.dukascopy.com/datafeed/%s/%04d/%02d/%02d/%02dh_ticks.bi5"
            % (simbolo, fecha.year, fecha.month - 1, fecha.day, hora))


def _descargar_hora(simbolo, fecha, hora, reintentos=2):
    for intento in range(reintentos):
        try:
            peticion = urllib.request.Request(_url(simbolo, fecha, hora), headers=UA)
            return lzma.decompress(urllib.request.urlopen(peticion, timeout=30).read())
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return b""
        except Exception:  # noqa: BLE001
            if intento + 1 == reintentos:
                raise
    return b""


def descargar_ticks(simbolo="EURUSD", horas=3, ahora=None, max_ticks=None):
    """Ticks reales de las últimas `horas` completas. Devuelve (ticks, procedencia)."""
    ahora = ahora or datetime.datetime.now(datetime.timezone.utc)
    ticks = []
    for atras in range(1, horas + 1):
        momento = ahora - datetime.timedelta(hours=atras)
        crudo = _descargar_hora(simbolo, momento, momento.hour)
        base = int(momento.replace(minute=0, second=0, microsecond=0).timestamp())
        for indice in range(0, len(crudo) - 19, 20):
            ms, ask, bid, _, _ = struct.unpack(">3i2f", crudo[indice:indice + 20])
            if ask <= 0 or bid <= 0 or ask < bid:
                continue
            ticks.append((base + ms / 1000.0, bid / ESCALA, ask / ESCALA))
    ticks.sort(key=lambda t: t[0])
    if max_ticks:
        ticks = ticks[-max_ticks:]
    procedencia = {"fuente": "dukascopy", "simbolo": simbolo,
                   "desde": ticks[0][0] if ticks else None,
                   "hasta": ticks[-1][0] if ticks else None,
                   "ticks": len(ticks)}
    return ticks, procedencia


class ProveedorDukascopy:
    """Proveedor secuencial compatible con el servicio visible."""

    def __init__(self, ticks, procedencia):
        if not ticks:
            raise ValueError("sin ticks de Dukascopy")
        self.ticks = list(ticks)
        self.procedencia = procedencia
        self.posicion = 0

    def tick(self, simbolo="EURUSD"):
        if self.posicion >= len(self.ticks):
            raise StopIteration("fin de ticks")
        ts, bid, ask = self.ticks[self.posicion]
        self.posicion += 1
        from .mt5.contratos import Tick
        return Tick(simbolo, ts, bid, ask)
