"""Supervisor de la colonia viva (MICELIO v6.1).

Resuelve exactamente esto: que la colonia no dependa de que alguien la mire.

* lanza la colonización como proceso hijo;
* si el hijo muere, **lo reinicia** con espera creciente, hasta un máximo;
* escribe un latido (`heartbeat.json`) con generación, colonias y hora;
* guarda una **instantánea versionable** (`experimentos/ESTADO_VIVO.json`) en cada
  latido: si esta sesión muere, otra instancia reanuda sin reconstruir la historia;
* reenvía al hijo los mecanismos conservados por experimentación
  (presión de diversidad y capacidades activas);
* no oculta fallos: cada reinicio queda registrado con su motivo.

Uso::

    python -m micelio.supervisor --base .runs/colonizacion-viva --heartbeat 2
    python -m micelio.supervisor --sin-capacidades --diversidad 0.0
"""

import argparse
import json
import os
import signal
import subprocess
import sys
import time

from .persistence import atomic_write_json, read_json

VERSION = "6.1"
MAX_REINICIOS_POR_DEFECTO = 100


def _ahora():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _leer_estado(base):
    try:
        estado = read_json(os.path.join(base, "estado.json"), None) or {}
    except OSError:
        try:
            estado = read_json(os.path.join(base, "estado.json.fallback"), None) or {}
        except OSError:
            estado = {}
    return {
        "generacion": estado.get("generacion"),
        "colonias": len(estado.get("colonias") or []),
        "espacios": len(estado.get("espacios") or {}),
        "actualizado": estado.get("actualizado"),
    }


def _comando(base, max_colonias, seed, diversidad, capacidades, mundo_abierto=True, novedad_cada=8):
    comando = [
        sys.executable, "-u", "-m", "micelio.colonizacion",
        "--reanudar",
        "--generaciones", "1000000",
        "--max-colonias", str(max_colonias),
        "--seed", str(seed),
        "--diversidad", str(diversidad),
        "--base", base,
    ]
    if capacidades:
        comando.append("--capacidades")
    if mundo_abierto:
        comando.extend(["--mundo-abierto", "--novedad-cada", str(novedad_cada)])
    return comando


def ejecutar(base=".runs/colonizacion-viva", max_reinicios=MAX_REINICIOS_POR_DEFECTO,
             espera_inicial=1.0, espera_maxima=30.0, heartbeat_segundos=5.0,
             max_colonias=400, seed=2026, diversidad=0.6, capacidades=True,
             mundo_abierto=True):
    os.makedirs(base, exist_ok=True)
    ruta_latido = os.path.join(base, "heartbeat.json")
    ruta_log = os.path.join(base, "supervisor.log")
    ruta_instantanea = os.path.join("experimentos", "ESTADO_VIVO.json")

    def log(texto):
        with open(ruta_log, "a", encoding="utf-8") as handle:
            handle.write("[%s] %s\n" % (_ahora(), texto))

    detener = {"valor": False}

    def _senal(_signum, _frame):
        detener["valor"] = True

    for nombre in ("SIGINT", "SIGTERM"):
        try:
            signal.signal(getattr(signal, nombre), _senal)
        except (AttributeError, ValueError, OSError):
            pass

    comando = _comando(base, max_colonias, seed, diversidad, capacidades, mundo_abierto)
    log("supervisor iniciado: %s" % " ".join(comando))

    reinicios = 0
    espera = espera_inicial
    while reinicios <= max_reinicios and not detener["valor"]:
        inicio = time.time()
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
                try:
                    os.makedirs(os.path.dirname(ruta_instantanea), exist_ok=True)
                    crudo = read_json(os.path.join(base, "estado.json"), None)
                    if crudo:
                        atomic_write_json(ruta_instantanea, crudo)
                except Exception as error:  # noqa: BLE001
                    log("instantanea fallida: %s" % error)
                atomic_write_json(ruta_latido, {
                    "latido": _ahora(),
                    "pid": proceso.pid,
                    "reinicios": reinicios,
                    "hijo_vivo": True,
                    "estado": estado,
                    "uptime_s": round(ahora - inicio, 1),
                    "mecanismos": {"diversidad": diversidad, "capacidades": capacidades},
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
    parser.add_argument("--max-colonias", type=int, default=400)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--diversidad", type=float, default=0.6)
    parser.add_argument("--sin-capacidades", action="store_true")
    parser.add_argument("--mundo-fijo", action="store_true",
                        help="desactiva la creacion de tareas nuevas (mundo abierto)")
    args = parser.parse_args(argv)
    resultado = ejecutar(
        base=args.base,
        max_reinicios=args.max_reinicios,
        espera_inicial=args.espera_inicial,
        espera_maxima=args.espera_maxima,
        heartbeat_segundos=args.heartbeat,
        max_colonias=args.max_colonias,
        seed=args.seed,
        diversidad=args.diversidad,
        capacidades=not args.sin_capacidades,
        mundo_abierto=not args.mundo_fijo,
    )
    print(json.dumps(resultado, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
