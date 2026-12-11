"""MICELIO en operación real: esporas persistentes + servidor web local observable.

Programa externo: Gymnasium 1.4.0 (CartPole-v1). Este modulo no simula un mercado:
conecta las esporas al entorno interactivo real que Gymnasium ejecuta y publica
su actividad en vivo por HTTP.
"""

import argparse
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if RAIZ not in sys.path:
    sys.path.insert(0, RAIZ)
DEPS = os.path.join(RAIZ, ".deps")
if DEPS not in sys.path:
    sys.path.insert(0, DEPS)

import gymnasium as gym  # noqa: E402

SALIDA_DEFECTO = os.path.join(RAIZ, ".runs", "operacion")


def discretizar(obs):
    pos, vel, ang, avel = [float(x) for x in obs]

    def b(valor, cortes):
        for i, corte in enumerate(cortes):
            if valor < corte:
                return i
        return len(cortes)

    return (b(pos, (-2.4, -1.2, 0.0, 1.2, 2.4)),
            b(vel, (-1.5, 0.0, 1.5)),
            b(ang, (-0.2, -0.05, 0.05, 0.2)),
            b(avel, (-1.5, 0.0, 1.5)))


class EsporaOperativa(threading.Thread):
    def __init__(self, operacion, identidad, rol, mision, semilla):
        super().__init__(daemon=True)
        self.operacion = operacion
        self.identidad = identidad
        self.rol = rol
        self.mision = mision
        self.semilla = semilla
        self.rng = __import__("random").Random(semilla)
        self.q = {}
        self.actualizaciones = 0
        self.ciclos = 0
        self.episodios = 0
        self.epsilon = 0.35
        self.retornos = []
        self.ultima_accion = None
        self.ultima_recompensa = 0.0
        self.retorno_actual = 0.0
        self.estado_visible = {}
        self._cargar()
        self.env = gym.make("CartPole-v1")
        self.obs, _ = self.env.reset(seed=semilla)

    def _ruta(self):
        return os.path.join(self.operacion.salida, "esporas", self.identidad + ".json")

    def _cargar(self):
        ruta = self._ruta()
        if os.path.exists(ruta):
            with open(ruta, "r", encoding="utf-8") as fh:
                d = json.load(fh)
            self.q = {k: {int(a): float(v) for a, v in fila.items()}
                      for k, fila in d.get("q", {}).items()}
            self.actualizaciones = d.get("actualizaciones", 0)
            self.ciclos = d.get("ciclos", 0)
            self.episodios = d.get("episodios", 0)
            self.epsilon = d.get("epsilon", 0.35)
            self.retornos = d.get("retornos", [])[-100:]

    def guardar(self):
        os.makedirs(os.path.dirname(self._ruta()), exist_ok=True)
        with open(self._ruta() + ".tmp", "w", encoding="utf-8") as fh:
            json.dump({"identidad": self.identidad, "rol": self.rol,
                       "mision": self.mision, "q": self.q,
                       "actualizaciones": self.actualizaciones,
                       "ciclos": self.ciclos, "episodios": self.episodios,
                       "epsilon": self.epsilon,
                       "retornos": self.retornos[-100:],
                       "guardado": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())},
                      fh, ensure_ascii=False)
        os.replace(self._ruta() + ".tmp", self._ruta())

    def _fila(self, clave):
        return self.q.setdefault(str(clave), {0: 0.0, 1: 0.0})

    def _decidir(self, obs):
        clave = discretizar(obs)
        fila = self._fila(clave)
        if self.rng.random() < self.epsilon:
            return self.rng.choice((0, 1)), clave
        return max((0, 1), key=lambda a: (fila[a], a)), clave

    def _aprender(self, clave, accion, recompensa, clave2, terminado):
        fila = self._fila(clave)
        objetivo = recompensa
        if not terminado:
            objetivo += 0.99 * max(self._fila(clave2).values())
        fila[accion] += 0.10 * (objetivo - fila[accion])
        self.actualizaciones += 1

    def run(self):
        while not self.operacion.detener.is_set():
            try:
                accion, clave = self._decidir(self.obs)
                obs2, recompensa, terminado, truncado, _ = self.env.step(accion)
                clave2 = discretizar(obs2)
                self._aprender(clave, accion, recompensa, clave2,
                               bool(terminado or truncado))
                self.ultima_accion = int(accion)
                self.ultima_recompensa = float(recompensa)
                self.retorno_actual += float(recompensa)
                self.ciclos += 1
                self.obs = obs2
                if terminado or truncado:
                    self.episodios += 1
                    self.retornos.append(self.retorno_actual)
                    self.retornos = self.retornos[-200:]
                    self.retorno_actual = 0.0
                    self.eps_decay()
                    self.obs, _ = self.env.reset(seed=self.semilla + self.episodios)
                if self.ciclos % 200 == 0:
                    self.guardar()
                self.operacion.actualizar(self)
            except Exception:  # noqa: BLE001
                time.sleep(0.1)

    def eps_decay(self):
        self.epsilon = max(0.03, self.epsilon * 0.985)

    def visible(self):
        primeros = self.retornos[:10]
        ultimos = self.retornos[-10:]
        media = lambda xs: sum(xs) / len(xs) if xs else 0.0
        return {"identidad": self.identidad, "rol": self.rol, "mision": self.mision,
                "ciclos": self.ciclos, "episodios": self.episodios,
                "actualizaciones": self.actualizaciones,
                "estados_q": len(self.q), "epsilon": round(self.epsilon, 3),
                "ultima_accion": self.ultima_accion,
                "ultima_recompensa": round(self.ultima_recompensa, 3),
                "retorno_actual": round(self.retorno_actual, 2),
                "mejor_retorno": max(self.retornos) if self.retornos else 0,
                "retorno_medio": round(media(self.retornos), 2),
                "retorno_medio_inicial": round(media(primeros), 2),
                "retorno_medio_actual": round(media(ultimos), 2),
                "mejora": round(media(ultimos) - media(primeros), 2),
                "historial": self.retornos[-30:]}


class Operacion:
    def __init__(self, salida=SALIDA_DEFECTO, puerto=8765):
        self.salida = salida
        self.puerto = puerto
        os.makedirs(os.path.join(salida, "esporas"), exist_ok=True)
        self.detener = threading.Event()
        self.bloqueo = threading.Lock()
        self.esporas = [
            EsporaOperativa(self, "espora-alfa", "exploradora",
                            "mantener el equilibrio y aprender decisiones", 11),
            EsporaOperativa(self, "espora-beta", "constructora",
                            "mejorar la politica explorada", 23),
        ]
        self.inicio = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        self.servidor = None

    def actualizar(self, espora):
        pass

    def estado(self):
        with self.bloqueo:
            return {"micelio": "operativo", "entorno": "Gymnasium 1.4.0 / CartPole-v1",
                    "inicio": self.inicio,
                    "actualizado": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "esporas": [e.visible() for e in self.esporas],
                    "url": "http://127.0.0.1:%d" % self.puerto}

    def arrancar(self):
        for espora in self.esporas:
            espora.start()
        self._servidor_web()

    def _servidor_web(self):
        operacion = self

        class Manejador(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _responder(self, codigo, cuerpo, tipo="application/json"):
                datos = cuerpo.encode("utf-8") if isinstance(cuerpo, str) else cuerpo
                self.send_response(codigo)
                self.send_header("Content-Type", tipo + "; charset=utf-8")
                self.send_header("Content-Length", str(len(datos)))
                self.end_headers()
                self.wfile.write(datos)

            def do_GET(self):
                if self.path.startswith("/estado"):
                    self._responder(200, json.dumps(operacion.estado(),
                                                    ensure_ascii=False))
                elif self.path.startswith("/health"):
                    self._responder(200, json.dumps({"ok": True}))
                else:
                    self._responder(200, HTML, "text/html")

        self.servidor = ThreadingHTTPServer(("127.0.0.1", self.puerto), Manejador)
        self.servidor.serve_forever()

    def parar(self):
        self.detener.set()
        for e in self.esporas:
            try:
                e.guardar()
            except Exception:  # noqa: BLE001
                pass
        if self.servidor:
            self.servidor.shutdown()


HTML = """<!doctype html><html lang="es"><head><meta charset="utf-8">
<title>MICELIO — operación</title>
<style>
body{font-family:ui-monospace,monospace;background:#0b0f14;color:#e6edf3;margin:0;padding:24px}
h1{color:#58a6ff;margin:0 0 4px}.sub{color:#8b949e;margin:0 0 18px}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:14px}
.card{border:1px solid #30363d;border-radius:8px;padding:14px;background:#0d1117}
.card h3{margin:0 0 8px;color:#3fb950;font-size:15px}
.k{display:flex;justify-content:space-between;padding:3px 0;border-bottom:1px solid #1f242c}
.k span:last-child{color:#58a6ff}
.bar{height:8px;background:#21262d;border-radius:4px;overflow:hidden;margin-top:6px}
.bar i{display:block;height:100%;background:#3fb950}
table{border-collapse:collapse;width:100%;margin-top:8px}
td,th{border:1px solid #30363d;padding:4px;text-align:left;font-size:13px}
</style></head><body>
<h1>MICELIO / OPERACIÓN REAL</h1>
<p class="sub" id="sub">conectando…</p>
<div class="grid" id="esporas"></div>
<div class="card" style="margin-top:14px"><h3>Aprendizaje por espora</h3>
<div id="aprendizaje"></div></div>
<div class="card" style="margin-top:14px"><h3>Actividad reciente</h3>
<div id="actividad">—</div></div>
<script>
async function refrescar(){
  try{
    const r=await fetch('/estado',{cache:'no-store'}); const d=await r.json();
    document.getElementById('sub').textContent =
      'entorno: '+d.entorno+' · actualizado: '+d.actualizado+' · '+d.url;
    let h='';
    d.esporas.forEach(e=>{
      h+='<div class="card"><h3>'+e.identidad+' · '+e.rol+'</h3>'+
         '<div class="k"><span>misión</span><span>'+e.mision+'</span></div>'+
         '<div class="k"><span>ciclos</span><span>'+e.ciclos+'</span></div>'+
         '<div class="k"><span>episodios</span><span>'+e.episodios+'</span></div>'+
         '<div class="k"><span>actualizaciones Q</span><span>'+e.actualizaciones+'</span></div>'+
         '<div class="k"><span>estados Q</span><span>'+e.estados_q+'</span></div>'+
         '<div class="k"><span>epsilon</span><span>'+e.epsilon+'</span></div>'+
         '<div class="k"><span>última acción</span><span>'+e.ultima_accion+'</span></div>'+
         '<div class="k"><span>retorno actual</span><span>'+e.retorno_actual+'</span></div>'+
         '<div class="k"><span>mejor retorno</span><span>'+e.mejor_retorno+'</span></div></div>';
    });
    document.getElementById('esporas').innerHTML=h;
    let a='<table><tr><th>espora</th><th>retorno inicial</th><th>retorno actual</th><th>mejora</th></tr>';
    d.esporas.forEach(e=>{a+='<tr><td>'+e.identidad+'</td><td>'+e.retorno_medio_inicial+
      '</td><td>'+e.retorno_medio_actual+'</td><td>'+e.mejora+'</td></tr>';});
    a+='</table>';
    document.getElementById('aprendizaje').innerHTML=a;
    let act='<table><tr><th>espora</th><th>retornos recientes</th></tr>';
    d.esporas.forEach(e=>{act+='<tr><td>'+e.identidad+'</td><td>'+
      (e.historial.slice(-12).join(' → ')||'—')+'</td></tr>';});
    act+='</table>';
    document.getElementById('actividad').innerHTML=act;
  }catch(err){document.getElementById('sub').textContent='desconectado: '+err;}
}
refrescar(); setInterval(refrescar,1000);
</script></body></html>"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--puerto", type=int, default=8765)
    parser.add_argument("--salida", default=SALIDA_DEFECTO)
    parser.add_argument("--segundos", type=float, default=0)
    args = parser.parse_args()
    operacion = Operacion(args.salida, args.puerto)
    print("MICELIO operativo en http://127.0.0.1:%d" % args.puerto, flush=True)
    if args.segundos:
        hilo = threading.Thread(target=lambda: (time.sleep(args.segundos),
                                                operacion.parar()), daemon=True)
        hilo.start()
    try:
        operacion.arrancar()
    except KeyboardInterrupt:
        operacion.parar()


if __name__ == "__main__":
    main()
