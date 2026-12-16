"""Servicio HTTP local para observar una espora mientras habita un entorno."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import signal
from pathlib import Path
from threading import Thread
from urllib.parse import urlparse


class _Handler(BaseHTTPRequestHandler):
    server_version = "MicelioHabitat/1.0"

    def do_GET(self):  # noqa: N802
        ruta = urlparse(self.path).path
        salida = Path(self.server.salida)
        if ruta == "/health":
            estado_path = salida / "estado.json"
            if not estado_path.exists():
                return self._responder(503, b'{"estado":"iniciando"}', "application/json")
            try:
                estado = json.loads(estado_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                return self._responder(503, b'{"estado":"checkpoint_no_disponible"}', "application/json")
            cuerpo = json.dumps({
                "estado": "ejecutando" if estado.get("corriendo") else "en_pausa_o_finalizado",
                "fase": estado.get("fase", "inicializando"),
                "identidad": estado.get("identidad"),
                "habitat": (estado.get("habitat") or {}).get("nombre"),
                "episodios": estado.get("episodios", 0),
                "pasos": estado.get("pasos", 0),
                "errores": estado.get("errores", 0),
                "error_detalle": estado.get("error_detalle"),
            }, ensure_ascii=False).encode("utf-8")
            return self._responder(200, cuerpo, "application/json; charset=utf-8")

        if ruta not in {"/", "/tablero.html"}:
            return self._responder(404, b"No encontrado", "text/plain; charset=utf-8")
        tablero = salida / "tablero.html"
        if not tablero.exists():
            cuerpo = ("<!doctype html><meta charset='utf-8'><meta http-equiv='refresh' "
                      "content='2'><title>MICELIO iniciando</title>"
                      "<h1>MICELIO está entrando al hábitat</h1>").encode("utf-8")
        else:
            try:
                cuerpo = tablero.read_bytes()
            except OSError:
                return self._responder(503, "Panel en actualización; vuelva a cargar.".encode("utf-8"), "text/plain; charset=utf-8")
        self._responder(200, cuerpo, "text/html; charset=utf-8")

    def _responder(self, codigo, cuerpo, tipo):
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("Cache-Control", "no-store, max-age=0")
        self.end_headers()
        self.wfile.write(cuerpo)

    def log_message(self, formato, *args):
        print("[dashboard] " + formato % args, flush=True)


def servir(organismo, episodios, semillas_evaluacion, host="127.0.0.1", puerto=8890,
           continuo=False):
    """Publica la dashboard y, en modo continuo, aprende hasta que se detenga."""
    servidor = ThreadingHTTPServer((host, int(puerto)), _Handler)
    servidor.salida = os.path.abspath(organismo.salida)
    organismo.estado["corriendo"] = True
    organismo.estado["fase"] = "iniciando"
    organismo.guardar()
    incremento_pasos = max(1, int(organismo.presupuesto))
    if continuo:
        organismo.presupuesto = int(organismo.estado.get("pasos", 0)) + incremento_pasos

    def ejecutar():
        try:
            while True:
                organismo.correr(episodios, semillas_evaluacion)
                if not continuo or (Path(organismo.salida) / "STOP").exists():
                    return
                organismo.presupuesto += incremento_pasos
                organismo.estado["corriendo"] = True
                organismo.estado["fase"] = "reanudando_aprendizaje"
                organismo._conectar_habitat()
                organismo.guardar()
        except Exception as error:  # noqa: BLE001
            organismo.estado["corriendo"] = False
            organismo.estado["fase"] = "error"
            organismo.estado["error_detalle"] = "%s: %s" % (
                type(error).__name__, error)
            organismo.guardar()
            import traceback
            traceback.print_exc()

    def detener(signum, frame):
        (Path(organismo.salida) / "STOP").touch()
        Thread(target=servidor.shutdown, name="micelio-parada", daemon=True).start()

    signal.signal(signal.SIGTERM, detener)
    trabajador = Thread(target=ejecutar, name="micelio-explorador", daemon=True)
    trabajador.start()
    print("Dashboard MICELIO: http://127.0.0.1:%d" % int(puerto), flush=True)
    print("Estado del organismo: http://127.0.0.1:%d/health" % int(puerto), flush=True)
    print("Aprendizaje continuo: %s" % ("activo" if continuo else "no"), flush=True)
    try:
        servidor.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        servidor.server_close()
        trabajador.join(timeout=8)
