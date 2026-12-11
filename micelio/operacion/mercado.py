"""MICELIO en operación real: datos públicos en vivo de Binance y esporas aprendiendo.

No envía órdenes reales: las posiciones y el P&L son simulados sobre precios
reales en vivo de Binance (API pública, sin claves). El entorno es externo y
los datos cambian en tiempo real.
"""

import json
import os
import random
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SALIDA = os.path.join(RAIZ, ".runs", "mercado")
PUERTO = 8899
SIMBOLOS = ["BTCUSDT", "ETHUSDT"]
API = "https://api.binance.com/api/v3/ticker/bookTicker?symbol="
FEE = 0.001
QTY = 0.01
CAPITAL = 10000.0


def _descargar(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))


class EsporaMercado(threading.Thread):
    def __init__(self, operacion, identidad, rol, simbolo, semilla):
        super().__init__(daemon=True)
        self.operacion = operacion
        self.identidad = identidad
        self.rol = rol
        self.simbolo = simbolo
        self.rng = random.Random(semilla)
        self.q = {}
        self.epsilon = 0.30
        self.actualizaciones = 0
        self.ciclos = 0
        self.posicion = 0
        self.entrada = 0.0
        self.equity = CAPITAL
        self.realizado = 0.0
        self.comision_entrada = 0.0
        self.historial = []
        self.ultima_accion = "WAIT"
        self.precios = []
        self.decisiones = {"BUY": 0, "SELL": 0, "CLOSE": 0, "WAIT": 0}
        self.errores = 0
        self._cargar()

    def _ruta(self):
        return os.path.join(SALIDA, "esporas", self.identidad + ".json")

    def _cargar(self):
        if os.path.exists(self._ruta()):
            try:
                d = json.load(open(self._ruta(), "r", encoding="utf-8"))
                self.q = {k: {int(a): float(v) for a, v in f.items()}
                          for k, f in d.get("q", {}).items()}
                self.epsilon = d.get("epsilon", 0.30)
                self.actualizaciones = d.get("actualizaciones", 0)
                self.ciclos = d.get("ciclos", 0)
                self.equity = d.get("equity", CAPITAL)
                self.realizado = d.get("realizado", 0.0)
                self.comision_entrada = d.get("comision_entrada", 0.0)
                self.historial = d.get("historial", [])[-200:]
            except Exception:  # noqa: BLE001
                pass

    def guardar(self):
        os.makedirs(os.path.dirname(self._ruta()), exist_ok=True)
        with open(self._ruta() + ".tmp", "w", encoding="utf-8") as fh:
            json.dump({"identidad": self.identidad, "rol": self.rol,
                       "simbolo": self.simbolo, "q": self.q,
                       "epsilon": self.epsilon,
                       "actualizaciones": self.actualizaciones,
                       "ciclos": self.ciclos, "equity": self.equity,
                       "realizado": self.realizado,
                       "comision_entrada": self.comision_entrada,
                       "historial": self.historial[-200:],
                       "guardado": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())},
                      fh, ensure_ascii=False)
        os.replace(self._ruta() + ".tmp", self._ruta())

    def _estado(self, bid, ask):
        self.precios.append((bid + ask) / 2.0)
        self.precios = self.precios[-20:]
        if len(self.precios) < 6:
            return "inicio|p%d" % self.posicion
        cambio = (self.precios[-1] - self.precios[-6]) / self.precios[-6]
        tendencia = "sube" if cambio > 0.0002 else ("baja" if cambio < -0.0002 else "lateral")
        spread = (ask - bid) / ((ask + bid) / 2)
        rango = "amplio" if spread > 0.0004 else "normal"
        return "%s|%s|p%d" % (tendencia, rango, self.posicion)

    def _fila(self, clave):
        return self.q.setdefault(clave, {"WAIT": 0.0, "BUY": 0.0,
                                         "SELL": 0.0, "CLOSE": 0.0})

    def _decidir(self, clave):
        fila = self._fila(clave)
        if self.rng.random() < self.epsilon:
            return self.rng.choice(["WAIT", "BUY", "SELL", "CLOSE"]), "exploracion"
        return max(fila, key=lambda a: (fila[a], a)), "explotacion"

    def _aprender(self, clave, accion, recompensa, clave2):
        fila = self._fila(clave)
        objetivo = recompensa
        if clave2 is not None:
            objetivo += 0.95 * max(self._fila(clave2).values())
        fila[accion] += 0.10 * (objetivo - fila[accion])
        self.actualizaciones += 1

    def paso(self, bid, ask):
        clave = self._estado(bid, ask)
        antes = self.equity + self._unrealized(bid, ask)
        accion, motivo = self._decidir(clave)
        if accion == "BUY" and self.posicion == 0:
            self.posicion = 1
            self.entrada = ask
            self.comision_entrada = ask * QTY * FEE
            self.equity -= self.comision_entrada
        elif accion == "SELL" and self.posicion == 0:
            self.posicion = -1
            self.entrada = bid
            self.comision_entrada = bid * QTY * FEE
            self.equity -= self.comision_entrada
        elif accion == "CLOSE" and self.posicion != 0:
            salida = bid if self.posicion > 0 else ask
            bruto = (salida - self.entrada) * self.posicion * QTY
            comision_salida = salida * QTY * FEE
            # El equity ya descontó la comisión de entrada al abrir.
            # Al cerrar se acredita el P&L bruto menos la comisión de salida.
            self.equity += bruto - comision_salida
            self.realizado += bruto - comision_salida - self.comision_entrada
            self.posicion = 0
            self.entrada = 0.0
            self.comision_entrada = 0.0
        self.ciclos += 1
        self.decisiones[accion] = self.decisiones.get(accion, 0) + 1
        self.ultima_accion = accion
        despues = self.equity + self._unrealized(bid, ask)
        recompensa = despues - antes
        self._aprender(clave, accion, recompensa, self._estado(bid, ask))
        self.epsilon = max(0.03, self.epsilon * 0.9995)
        return {"accion": accion, "motivo": motivo, "clave": clave,
                "recompensa": round(recompensa, 6)}

    def _unrealized(self, bid, ask):
        if self.posicion == 0:
            return 0.0
        return ((bid - self.entrada) if self.posicion > 0 else (self.entrada - ask)) * QTY

    def valor(self, bid, ask):
        return self.equity + self._unrealized(bid, ask)

    def guardar_estado(self, bid, ask):
        self.equity += self._unrealized(bid, ask)
        self.posicion = 0
        self.entrada = 0.0
        self.historial.append(round(self.equity, 2))
        self.historial = self.historial[-200:]
        self.guardar()

    def visible(self, bid, ask):
        return {"identidad": self.identidad, "rol": self.rol,
                "simbolo": self.simbolo, "ciclos": self.ciclos,
                "actualizaciones": self.actualizaciones,
                "estados_q": len(self.q), "epsilon": round(self.epsilon, 3),
                "posicion": "LONG" if self.posicion > 0 else (
                    "SHORT" if self.posicion < 0 else "FLAT"),
                "ultima_accion": self.ultima_accion,
                "decisiones": self.decisiones,
                "equity": round(self.equity + self._unrealized(bid, ask), 2),
                "pnl": round(self.equity + self._unrealized(bid, ask) - CAPITAL, 2),
                "realizado": round(self.realizado, 2),
                "historial": self.historial[-20:],
                "errores": self.errores}


class OperacionMercado:
    def __init__(self):
        os.makedirs(os.path.join(SALIDA, "esporas"), exist_ok=True)
        self.detener = threading.Event()
        self.mercado = {}
        self.ts_mercado = {}
        self.inicio = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        self.esporas = [
            EsporaMercado(self, "espora-alfa", "momentum BTCUSDT", "BTCUSDT", 11),
            EsporaMercado(self, "espora-beta", "retorno ETHUSDT", "ETHUSDT", 23),
        ]
        self.servidor = None

    def _precios(self):
        for simbolo in SIMBOLOS:
            try:
                d = _descargar(API + simbolo)
                bid = float(d["bidPrice"])
                ask = float(d["askPrice"])
                self.mercado[simbolo] = {"bid": bid, "ask": ask}
                self.ts_mercado[simbolo] = time.strftime("%H:%M:%S", time.gmtime())
            except Exception:  # noqa: BLE001
                pass

    def estado(self):
        esporas = []
        for e in self.esporas:
            p = self.mercado.get(e.simbolo, {})
            esporas.append(e.visible(p.get("bid", 0), p.get("ask", 0)))
        return {"micelio": "operativo", "modo": "datos reales Binance en vivo · posiciones simuladas",
                "entorno": "Binance Public API (spot)", "inicio": self.inicio,
                "actualizado": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "mercado": self.mercado, "marcas": self.ts_mercado,
                "esporas": esporas,
                "url": "http://127.0.0.1:%d" % PUERTO}

    def bucle(self):
        while not self.detener.is_set():
            self._precios()
            for e in self.esporas:
                p = self.mercado.get(e.simbolo)
                if not p:
                    continue
                try:
                    e.paso(p["bid"], p["ask"])
                except Exception:  # noqa: BLE001
                    e.errores += 1
            time.sleep(1.0)

    def _servidor(self):
        operacion = self

        class Manejador(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                if self.path.startswith("/estado"):
                    datos = json.dumps(operacion.estado(), ensure_ascii=False).encode()
                    self.send_response(200)
                else:
                    datos = HTML.encode("utf-8")
                    self.send_response(200)
                self.send_header("Content-Type",
                                 ("application/json" if self.path.startswith("/estado")
                                  else "text/html") + "; charset=utf-8")
                self.send_header("Content-Length", str(len(datos)))
                self.end_headers()
                self.wfile.write(datos)

        self.servidor = ThreadingHTTPServer(("127.0.0.1", PUERTO), Manejador)
        self.servidor.serve_forever()

    def arrancar(self):
        threading.Thread(target=self.bucle, daemon=True).start()
        self._servidor()


HTML = """<!doctype html><html lang="es"><head><meta charset="utf-8">
<title>MICELIO — mercado real</title>
<style>
body{font-family:ui-monospace,monospace;background:#0b0f14;color:#e6edf3;margin:0;padding:24px}
h1{color:#58a6ff;margin:0 0 4px}.sub{color:#8b949e;margin:0 0 18px}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:14px}
.card{border:1px solid #30363d;border-radius:8px;padding:14px;background:#0d1117}
.card h3{margin:0 0 8px;color:#3fb950;font-size:15px}
.k{display:flex;justify-content:space-between;padding:3px 0;border-bottom:1px solid #1f242c}
.k span:last-child{color:#58a6ff}
table{border-collapse:collapse;width:100%;margin-top:8px}
td,th{border:1px solid #30363d;padding:4px;text-align:left;font-size:13px}
</style></head><body>
<h1>MICELIO / MERCADO EN VIVO</h1>
<p class="sub" id="sub">conectando a Binance…</p>
<div class="grid" id="libro"></div>
<div class="grid" id="esporas" style="margin-top:14px"></div>
<div class="card" style="margin-top:14px"><h3>Aprendizaje</h3><div id="aprendizaje"></div></div>
<script>
async function r(){
 try{
  const d=await (await fetch('/estado',{cache:'no-store'})).json();
  document.getElementById('sub').textContent =
    d.entorno+' · datos reales en vivo · actualizado '+d.actualizado+' · '+d.url;
  let libro='';
  for (const [s,p] of Object.entries(d.mercado)){
    const mid=(p.bid+p.ask)/2, sp=(p.ask-p.bid)/mid*10000;
    libro+='<div class="card"><h3>'+s+'</h3>'+
      '<div class="k"><span>bid</span><span>'+p.bid+'</span></div>'+
      '<div class="k"><span>ask</span><span>'+p.ask+'</span></div>'+
      '<div class="k"><span>spread</span><span>'+sp.toFixed(2)+' bps</span></div>'+
      '<div class="k"><span>marca</span><span>'+d.marcas[s]+' UTC</span></div></div>';
  }
  document.getElementById('libro').innerHTML=libro;
  let h='';
  d.esporas.forEach(e=>{
    h+='<div class="card"><h3>'+e.identidad+' · '+e.rol+'</h3>'+
      '<div class="k"><span>símbolo</span><span>'+e.simbolo+'</span></div>'+
      '<div class="k"><span>ciclos</span><span>'+e.ciclos+'</span></div>'+
      '<div class="k"><span>posición</span><span>'+e.posicion+'</span></div>'+
      '<div class="k"><span>equity</span><span>'+e.equity+'</span></div>'+
      '<div class="k"><span>P&L</span><span>'+e.pnl+'</span></div>'+
      '<div class="k"><span>última acción</span><span>'+e.ultima_accion+'</span></div>'+
      '<div class="k"><span>actualizaciones Q</span><span>'+e.actualizaciones+'</span></div>'+
      '<div class="k"><span>epsilon</span><span>'+e.epsilon+'</span></div></div>';
  });
  document.getElementById('esporas').innerHTML=h;
  let a='<table><tr><th>espora</th><th>estados Q</th><th>BUY/SELL/CLOSE/WAIT</th><th>P&L</th></tr>';
  d.esporas.forEach(e=>{
    a+='<tr><td>'+e.identidad+'</td><td>'+e.estados_q+'</td><td>'+
      [e.decisiones.BUY,e.decisiones.SELL,e.decisiones.CLOSE,e.decisiones.WAIT].join(' / ')+
      '</td><td>'+e.pnl+'</td></tr>';
  });
  document.getElementById('aprendizaje').innerHTML=a+'</table>';
 }catch(e){document.getElementById('sub').textContent='desconectado';}
}
r(); setInterval(r,1000);
</script></body></html>"""


if __name__ == "__main__":
    OperacionMercado().arrancar()
