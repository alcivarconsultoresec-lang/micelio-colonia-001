"""MICELIO visible: flujo de datos, agente con decisiones y tablero.

Modo mock y modo MT5 real separados. No envía órdenes: esta entrega es
observación + señales + registro. Cualquier ejecución requiere otra capa.
"""

import argparse
import html
import datetime
import json
import os
import statistics
import time

from .adaptador import AdaptadorMT5, ErrorMT5
from .mock import ProveedorMock


class AgenteDecision:
    identidad = "agente-momentum-v1"
    version = 1

    def __init__(self, ventana=5, umbral=0.00015):
        self.ventana = ventana
        self.umbral = umbral
        self.precios = []
        self.difs = []

    def observar(self, precio):
        self.precios.append(float(precio))
        self.precios = self.precios[-(self.ventana + 1):]
        if len(self.precios) < self.ventana + 1:
            return {"decision": "WAIT", "razon": "historico insuficiente",
                    "agente": self.identidad, "version": self.version}
        self.difs.append(self.precios[-1] - self.precios[-2])
        self.difs = self.difs[-50:]
        vol = statistics.pstdev(self.difs) if len(self.difs) > 3 else 0.0
        umbral = max(1e-7, 0.8 * vol)
        cambio = self.precios[-1] - self.precios[0]
        razon = "cambio=%+.6f umbral=%.6f en %d obs" % (cambio, umbral, self.ventana)
        if cambio > umbral:
            return {"decision": "BUY", "razon": razon, "agente": self.identidad,
                    "version": self.version}
        if cambio < -umbral:
            return {"decision": "SELL", "razon": razon, "agente": self.identidad,
                    "version": self.version}
        return {"decision": "WAIT", "razon": razon, "agente": self.identidad,
                "version": self.version}


def _dashboard(ruta, estado, filas):
    total = len(filas)
    compras = sum(1 for f in filas if f.get("decision") == "BUY")
    ventas = sum(1 for f in filas if f.get("decision") == "SELL")
    esperas = total - compras - ventas
    cuerpo = "".join(
        "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
            html.escape(str(f.get("ts", ""))), html.escape(str(f.get("simbolo", ""))),
            html.escape(str(f.get("precio", ""))), html.escape(str(f.get("decision", ""))),
            html.escape(str(f.get("razon", "")))) for f in filas[-25:])
    contenido = """<!doctype html><html><head><meta charset="utf-8">
<title>MICELIO MT5</title><style>body{font-family:monospace;background:#111;color:#ddd}
table{border-collapse:collapse}td,th{border:1px solid #444;padding:4px}</style></head>
<body><h2>MICELIO — observación MT5</h2>
<p>modo: <b>%s</b> · conectado: <b>%s</b> · tick: %s</p>
<p>observaciones: %d · BUY: %d · SELL: %d · WAIT: %d · agente: %s v%d</p>
<p>%s</p><table><tr><th>ts</th><th>símbolo</th><th>precio</th><th>decisión</th>
<th>razón</th></tr>%s</table>
<p>Esta entrega NO envía órdenes. Datos mock si el modo es MOCK.</p>
</body></html>""" % (html.escape(str(estado.get("modo"))),
                    html.escape(str(estado.get("conectado"))),
                    html.escape(str(estado.get("ultima_actualizacion"))),
                    total, compras, ventas, esperas,
                    AgenteDecision.identidad, AgenteDecision.version,
                    html.escape(str(estado.get("detalle", ""))), cuerpo)
    with open(ruta, "w", encoding="utf-8") as fh:
        fh.write(contenido)


def ejecutar(modo="mock", simbolo="EURUSD", ticks=200, salida=".runs/mt5",
             ruta_terminal=None, deps=None, pausa=0.0, horas=3, proveedor=None):
    os.makedirs(salida, exist_ok=True)
    ruta_jsonl = os.path.join(salida, "observaciones.jsonl")
    ruta_html = os.path.join(salida, "tablero.html")
    ruta_estado = os.path.join(salida, "estado.json")
    filas = []
    if os.path.exists(ruta_jsonl):
        with open(ruta_jsonl, "r", encoding="utf-8") as fh:
            filas = [json.loads(l) for l in fh if l.strip()]
    estado = {"modo": modo.upper(), "conectado": False, "ultima_actualizacion": "",
              "detalle": ""}
    if modo == "mt5":
        adaptador = AdaptadorMT5(ruta_terminal=ruta_terminal, deps=deps)
        try:
            adaptador.conectar()
            estado.update({"conectado": True, "detalle": "conexión de solo lectura"})
            proveedor = adaptador
        except ErrorMT5 as error:
            estado.update({"detalle": "BLOQUEO: %s" % error})
            with open(ruta_estado, "w", encoding="utf-8") as fh:
                json.dump(estado, fh, ensure_ascii=False, indent=2)
            _dashboard(ruta_html, estado, filas)
            return {"estado": estado, "filas": len(filas), "bloqueo": str(error)}
    elif modo == "dukascopy":
        from ..dukascopy import ProveedorDukascopy, descargar_ticks
        if proveedor is None:
            lista, procedencia = [], {}
            try:
                lista, procedencia = descargar_ticks(simbolo, horas=horas)
            except Exception as error:  # noqa: BLE001
                estado["detalle"] = "sin datos frescos: %s" % error
            if not lista:
                from ...game001.hist import cargar_ticks
                lista = cargar_ticks(simbolo, max_ticks=max(500, int(ticks) + 200))
                procedencia = {"fuente": "dukascopy_cache", "simbolo": simbolo,
                               "ticks": len(lista)}
            proveedor = ProveedorDukascopy(lista, procedencia)
        estado.update({"conectado": True, "modo": "DUKASCOPY",
                       "detalle": "datos reales (dukascopy)"})
        estado.update({"conectado": True, "modo": "DUKASCOPY",
                       "detalle": "datos reales de %s ticks" % procedencia["ticks"]})
    agente = AgenteDecision()
    with open(ruta_jsonl, "a", encoding="utf-8") as fh:
        for i in range(int(ticks)):
            if os.path.exists(os.path.join(salida, "STOP")):
                estado["detalle"] = "detenido por archivo STOP"
                break
            try:
                tick = proveedor.tick(simbolo)
            except StopIteration:
                estado["detalle"] = "fin del flujo de datos"
                break
            precio = (tick.bid + tick.ask) / 2.0
            decision = agente.observar(precio)
            sello = (datetime.datetime.fromtimestamp(tick.ts, datetime.timezone.utc)
                     .strftime("%Y-%m-%dT%H:%M:%SZ") if tick.ts > 0
                     else time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
            fila = {"ts": sello,
                    "simbolo": simbolo, "precio": round(precio, 6),
                    "bid": tick.bid, "ask": tick.ask, "mock": modo == "mock",
                    "fuente": modo, **decision}
            fh.write(json.dumps(fila, ensure_ascii=False) + "\n")
            fh.flush()
            filas.append(fila)
            estado["ultima_actualizacion"] = fila["ts"]
            if i % 10 == 0:
                _dashboard(ruta_html, estado, filas)
            if pausa:
                time.sleep(pausa)
    _dashboard(ruta_html, estado, filas)
    with open(ruta_estado, "w", encoding="utf-8") as fh:
        json.dump(estado, fh, ensure_ascii=False, indent=2)
    return {"estado": estado, "filas": len(filas), "nuevas": int(ticks)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--modo", choices=["mock", "mt5", "dukascopy"], default="mock")
    parser.add_argument("--simbolo", default="EURUSD")
    parser.add_argument("--ticks", type=int, default=200)
    parser.add_argument("--salida", default=".runs/mt5")
    parser.add_argument("--ruta-terminal", default=None)
    parser.add_argument("--deps", default=None)
    parser.add_argument("--pausa", type=float, default=0.0)
    parser.add_argument("--horas", type=int, default=3)
    args = parser.parse_args()
    resultado = ejecutar(args.modo, args.simbolo, args.ticks, args.salida,
                         args.ruta_terminal, args.deps, args.pausa, args.horas)
    print(json.dumps(resultado, ensure_ascii=False, indent=2))
