"""Supervisor de la colonia viva (MICELIO v6).

Qué resuelve, exactamente: que la colonia no dependa de que un humano —ni un
agente— esté mirando. El supervisor:

* lanza la colonización como proceso hijo;
* si el hijo muere (excepción, cierre del sistema, kill), **lo reinicia** con
  espera creciente, hasta un máximo configurable;
* escribe un latido (`heartbeat.json`) con generación, colonias y hora, para que
  cualquier observador detecte si el sistema dejó de latir;
* al recibir una señal de cierre, guarda el estado del hijo y termina ordenado;
* no oculta fallos: cada reinicio queda registrado con su motivo.

La continuidad real vive en el `estado.json` de la colonia: el hijo siempre
arranca con `--reanudar`, así que un reinicio no pierde generaciones.

Uso::

    python -m micelio.supervisor --base .runs/colonizacion-viva --heartbeat 5
"""

import argparse
import json
import os
import signal
import subprocess
import sys
import time

from .persistence import atomic_write_json, read_json

VERSION = "1.0"
MAX_REINICIOS_POR_DEFECTO = 100


def _ahora():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _leer_estado(base):
    estado = read_json(os.path.join(base, "estado.json"), None) or {}
    return {
        "generacion": estado.get("generacion"),
        "colonias": len(estado.get("colonias") or []),
        "espacios": len(estado.get("espacios") or {}),
        "actualizado": estado.get("actualizado"),
    }


def ejecutar(base=".runs/colonizacion-viva", max_reinicios=MAX_REINICIOS_POR_DEFECTO,
             espera_inicial=1.0, espera_maxima=30.0, heartbeat_segundos=5.0,
             max_colonias=200, seed=2026):
    os.makedirs(base, exist_ok=True)
    ruta_latido = os.path.join(base, "heartbeat.json")
    ruta_log = os.path.join(base, "supervisor.log")

    def log(texto):
        with open(ruta_log, "a", encoding="utf-8") as handle:
            handle.write("[%s] %s\n" % (_ahora(), texto))

    detener = {"valor": False}

    def _senal(_signum, _frame):
        detener["valor"] = True

    try:
        signal.signal(signal.SIGINT, _senal)
        signal.signal(signal.SIGTERM, _senal)
    except (ValueError, OSError):  # plataformas sin esas señales
        pass

    comando = [sys.executable, "-u", "-m", "micelio.colonizacion",
               "--reanudar", "--generaciones", "100000",
               "--max-colonias", str(max_colonias), "--seed", str(seed),
               "--base", base]
    log("supervisor iniciado: %s" % " ".join(comando))

    reinicios = 0
    espera = espera_inicial
    while reinicios <= max_reinicios and not detener["valor"]:
        inicio = time.time()
        proceso = None
        try:
            proceso = subprocess.Popen(comando, cwd=os.getcwd())
        except Exception as error:  # noqa: BLE001
            log("no se pudo lanzar el hijo: %s" % error)
            time.sleep(espera)
            espera = min(espera_maxima, espera * 2)
            reinicios += 1
            continue

        ultimo_latido = 0.0
        while not detener["valor"]:
            codigo = proceso.poll()
            if codigo is not None:
                break
            ahora = time.time()
            if ahora - ultimo_latido >= heartbeat_segundos:
                estado = _leer_estado(base)
                # Instantánea versionable: si esta sesión muere, el estado queda
                # en el repositorio para que otra instancia reanude sin reconstruir.
                try:
                    instantanea = os.path.join("experimentos", "ESTADO_VIVO.json")
                    os.makedirs(os.path.dirname(instantanea), exist_ok=True)
                    atomic_write_json(instantanea, read_json(
                        os.path.join(base, "estado.json"), {}) or {})
                except Exception:  # noqa: BLE001 - la instantánea no debe matar al supervisor
                    pass
                atomic_write_json(ruta_latido, {
                    "latido": _ahora(),
                    "pid": proceso.pid,
                    "reinicios": reinicios,
                    "hijo_vivo": True,
                    "estado": estado,
                    "uptime_s": round(ahora - inicio, 1),
                })
                ultimo_latido = ahora
            time.sleep(0.2)

        if detener["valor"]:
            log("señal de cierre: terminando hijo")
            try:
                proceso.terminate()
                proceso.wait(timeout=15)
            except Exception:  # noqa: BLE001
                try:
                    proceso.kill()
                except Exception:  # noqa: BLE001
                    pass
            break

        codigo = proceso.returncode
        estado = _leer_estado(base)
        log("hijo terminado codigo=%s generacion=%s colonias=%s; reinicio %d" % (
            codigo, estado.get("generacion"), estado.get("colonias"), reinicios + 1))
        reinicios += 1
        time.sleep(espera)
        espera = min(espera_maxima, espera * 2)

    estado_final = _leer_estado(base)
    atomic_write_json(ruta_latido, {
        "latido": _ahora(),
        "reinicios": reinicios,
        "hijo_vivo": False,
        "estado": estado_final,
        "motivo_fin": "cierre solicitado" if detener["valor"] else "maximo de reinicios",
    })
    log("supervisor detenido tras %d reinicio(s). estado=%s" % (reinicios, estado_final))
    return {"reinicios": reinicios, "estado_final": estado_final, "latido": ruta_latido}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Supervisor de la colonia MICELIO")
    parser.add_argument("--base", default=".runs/colonizacion-viva")
    parser.add_argument("--max-reinicios", type=int, default=MAX_REINICIOS_POR_DEFECTO)
    parser.add_argument("--espera-inicial", type=float, default=1.0)
    parser.add_argument("--espera-maxima", type=float, default=30.0)
    parser.add_argument("--heartbeat", type=float, default=5.0)
    parser.add_argument("--max-colonias", type=int, default=200)
    parser.add_argument("--seed", type=int, default=2026)
    args = parser.parse_args(argv)
    resultado = ejecutar(base=args.base, max_reinicios=args.max_reinicios,
                         espera_inicial=args.espera_inicial,
                         espera_maxima=args.espera_maxima,
                         heartbeat_segundos=args.heartbeat,
                         max_colonias=args.max_colonias, seed=args.seed)
    print(json.dumps(resultado, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
