"""MICELIO visible: flujo de datos, agente con decisiones y tablero.

Modo mock y modo MT5 real separados. No envía órdenes: esta entrega es
observación + señales + registro. Cualquier ejecución requiere otra capa.
"""

import argparse
import html
import json
import os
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

    def observar(self, precio):
        self.precios.append(float(precio))
        self.precios = self.precios[-(self.ventana + 1):]
        if len(self.precios) < self.ventana + 1:
            return {"decision": "WAIT", "razon": "historico insuficiente",
                    "agente": self.identidad, "version": self.version}
        cambio = self.precios[-1] - self.precios[0]
        razon = "cambio=%+.6f en %d observaciones" % (cambio, self.ventana)
        if cambio > self.umbral:
            return {"decision": "BUY", "razon": razon, "agente": self.identidad,
                    "version": self.version}
        if cambio < -self.umbral:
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
             ruta_terminal=None, deps=None, pausa=0.0):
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
    else:
        proveedor = ProveedorMock()
        estado.update({"conectado": True, "detalle": "datos sintéticos (mock)"})
    agente = AgenteDecision()
    with open(ruta_jsonl, "a", encoding="utf-8") as fh:
        for i in range(int(ticks)):
            if os.path.exists(os.path.join(salida, "STOP")):
                estado["detalle"] = "detenido por archivo STOP"
                break
            tick = proveedor.tick(simbolo)
            precio = (tick.bid + tick.ask) / 2.0
            decision = agente.observar(precio)
            fila = {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "simbolo": simbolo, "precio": round(precio, 6),
                    "bid": tick.bid, "ask": tick.ask, "mock": modo != "mt5",
                    **decision}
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
    parser.add_argument("--modo", choices=["mock", "mt5"], default="mock")
    parser.add_argument("--simbolo", default="EURUSD")
    parser.add_argument("--ticks", type=int, default=200)
    parser.add_argument("--salida", default=".runs/mt5")
    parser.add_argument("--ruta-terminal", default=None)
    parser.add_argument("--deps", default=None)
    parser.add_argument("--pausa", type=float, default=0.0)
    args = parser.parse_args()
    resultado = ejecutar(args.modo, args.simbolo, args.ticks, args.salida,
                         args.ruta_terminal, args.deps, args.pausa)
    print(json.dumps(resultado, ensure_ascii=False, indent=2))
