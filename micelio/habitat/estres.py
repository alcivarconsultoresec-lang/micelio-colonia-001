"""Estrés a escala: muchos ensayos independientes y análisis estadístico.

Diseño factorial:

- 2 familias (pedidos, contactos)
- N semillas independientes
- 3 condiciones por semilla y familia:
  * ``seleccion``: linaje que mide y conserva mejoras,
  * ``aleatorio``: mismas mutaciones sin medir (caminata),
  * ``reparacion``: caminata que además repara bloques rotos.

Cada ensayo registra trayectoria generación a generación, operadores aplicados,
puntuaciones en desarrollo/reservado/nuevos, número de ejecuciones del sandbox y
duración. El análisis calcula medias, desviación, intervalos bootstrap, t pareada,
tamaño del efecto y tasa de fracaso.

Objetivo: datos suficientes para decidir si la selección supera a los controles,
no una anécdota agradable.
"""

import argparse
import hashlib
import json
import math
import os
import random
import shutil
import time

from . import evolucion_familias as ef

DIR = os.path.join("experimentos", "habitat")
GENERACIONES = 5
MUTANTES = 3
CONDICIONES = ("seleccion", "aleatorio", "reparacion")


def _ahora():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _media(valores):
    return sum(valores) / max(1, len(valores))


def _sd(valores):
    if len(valores) < 2:
        return 0.0
    m = _media(valores)
    return math.sqrt(sum((v - m) ** 2 for v in valores) / (len(valores) - 1))


def _t_pareada(diferencias):
    n = len(diferencias)
    if n < 2:
        return {"n": n, "media": _media(diferencias), "t": 0.0,
                "sd": 0.0, "d": 0.0}
    media = _media(diferencias)
    sd = _sd(diferencias)
    t = media / (sd / math.sqrt(n)) if sd else float("inf")
    return {"n": n, "media": round(media, 6), "sd": round(sd, 6),
            "t": round(t, 4) if math.isfinite(t) else 999.0,
            "d": round(media / sd, 4) if sd else 0.0}


def _bootstrap(diferencias, remuestreos=4000, semilla=7):
    if len(diferencias) < 3:
        return None
    rng = random.Random(semilla)
    medias = []
    for _ in range(remuestreos):
        muestra = [rng.choice(diferencias) for _ in diferencias]
        medias.append(_media(muestra))
    medias.sort()
    return {"ic95": [round(medias[int(0.025 * len(medias))], 6),
                     round(medias[int(0.975 * len(medias)) - 1], 6)],
            "remuestreos": remuestreos}


def _t_critico_95(df):
    tabla = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447,
             7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228, 11: 2.201, 12: 2.179,
             13: 2.160, 14: 2.145, 15: 2.131, 16: 2.120, 17: 2.110,
             18: 2.101, 19: 2.093, 20: 2.086, 21: 2.080, 22: 2.074,
             23: 2.069, 24: 2.064, 25: 2.060, 26: 2.056, 27: 2.052,
             28: 2.048, 29: 2.045, 30: 2.042}
    return tabla.get(df, 1.96)


def _ensayo(familia, semilla, condicion):
    """Un ensayo independiente. Devuelve registro completo y no lanza excepciones."""
    inicio = time.time()
    ejecuciones = [0]
    codigo = ef.FAMILIAS[familia]["base"]
    rng = random.Random(semilla * 1000 + (hash(familia) % 97) + len(condicion))

    def puntuar(c):
        ejecuciones[0] += 1
        return ef.puntuar(c, ef.FAMILIAS[familia]["desarrollo"])

    def puntuar_res(c):
        ejecuciones[0] += 1
        return ef.puntuar(c, ef.FAMILIAS[familia]["reservado"])

    trayectoria = []
    operadores = {}
    try:
        dev = puntuar(codigo)
        for generacion in range(1, GENERACIONES + 1):
            if condicion == "seleccion":
                candidatos = []
                for _ in range(MUTANTES):
                    mutacion = ef.mutar(codigo, familia, rng)
                    if mutacion is None:
                        continue
                    operadores[mutacion["operador"]] = operadores.get(
                        mutacion["operador"], 0) + 1
                    candidatos.append({"codigo": mutacion["codigo"],
                                       "dev": puntuar(mutacion["codigo"])})
                if not candidatos:
                    break
                elegido = max(candidatos, key=lambda c: c["dev"])
                if elegido["dev"] > dev:
                    codigo, dev = elegido["codigo"], elegido["dev"]
            else:
                for _ in range(MUTANTES):
                    mutacion = ef.mutar(codigo, familia, rng,
                                        permitir_reparar=(condicion == "reparacion"))
                    if mutacion is None:
                        continue
                    operadores[mutacion["operador"]] = operadores.get(
                        mutacion["operador"], 0) + 1
                    codigo = mutacion["codigo"]
                dev = puntuar(codigo)
            trayectoria.append({"generacion": generacion, "dev": dev,
                                "genes": sorted(ef.genes_presentes(codigo))})
        return {
            "familia": familia, "semilla": semilla, "condicion": condicion,
            "ok": True, "dev": dev, "reservado": puntuar_res(codigo),
            "nuevos": ef.puntuar(codigo, ef.FAMILIAS[familia]["nuevos"]),
            "genes": sorted(ef.genes_presentes(codigo)),
            "hash": hashlib.sha256(codigo.encode("utf-8")).hexdigest()[:16],
            "operadores": operadores, "trayectoria": trayectoria,
            "ejecuciones": ejecuciones[0],
            "duracion_ms": int((time.time() - inicio) * 1000),
        }
    except Exception as error:  # noqa: BLE001 - un ensayo no debe tumbar el estrés
        return {"familia": familia, "semilla": semilla, "condicion": condicion,
                "ok": False, "error": "%s: %s" % (type(error).__name__, error),
                "duracion_ms": int((time.time() - inicio) * 1000),
                "ejecuciones": ejecuciones[0]}


def _agregar(ensayos):
    resumen = {}
    for familia in sorted({e["familia"] for e in ensayos}):
        por_condicion = {}
        for condicion in CONDICIONES:
            valores = [e for e in ensayos if e["familia"] == familia
                       and e["condicion"] == condicion]
            validos = [e for e in valores if e.get("ok")]
            reservados = [e["reservado"] for e in validos]
            por_condicion[condicion] = {
                "n": len(valores), "validos": len(validos),
                "fracasos": len(valores) - len(validos),
                "reservado_media": round(_media(reservados), 6) if reservados else None,
                "reservado_sd": round(_sd(reservados), 6) if reservados else None,
                "nuevos_media": round(_media([e["nuevos"] for e in validos]), 6)
                if validos else None,
                "ejecuciones_media": round(_media([e["ejecuciones"] for e in validos]), 1)
                if validos else None,
                "duracion_media_ms": round(_media([e["duracion_ms"] for e in validos]), 1)
                if validos else None,
            }
        # comparaciones pareadas por semilla
        def por_semilla(condicion):
            return {e["semilla"]: e["reservado"] for e in ensayos
                    if e["familia"] == familia and e["condicion"] == condicion
                    and e.get("ok")}
        seleccion = por_semilla("seleccion")
        comparaciones = {}
        for condicion in ("aleatorio", "reparacion"):
            control = por_semilla(condicion)
            comunes = sorted(set(seleccion) & set(control))
            diferencias = [round(seleccion[s] - control[s], 6) for s in comunes]
            prueba = _t_pareada(diferencias)
            t_critico = _t_critico_95(max(1, prueba["n"] - 1))
            comparaciones[condicion] = {
                "semillas_pareadas": comunes, "diferencias": diferencias,
                "t_pareada": prueba,
                "t_critico_95": t_critico,
                "significativa_95": bool(abs(prueba["t"]) > t_critico)
                if prueba["n"] >= 2 else False,
                "gana_seleccion": sum(1 for d in diferencias if d > 0),
                "pierde_seleccion": sum(1 for d in diferencias if d < 0),
                "empates": sum(1 for d in diferencias if d == 0),
                "bootstrap": _bootstrap(diferencias),
            }
        resumen[familia] = {"condiciones": por_condicion,
                            "comparaciones": comparaciones}
    # global: selección vs cada control, todas las familias juntas
    global_dif = {}
    for condicion in ("aleatorio", "reparacion"):
        diferencias = []
        for familia in resumen:
            diferencias.extend(resumen[familia]["comparaciones"][condicion]["diferencias"])
        prueba = _t_pareada(diferencias)
        global_dif[condicion] = {
            "diferencias": diferencias, "t_pareada": prueba,
            "t_critico_95": _t_critico_95(max(1, prueba["n"] - 1)),
            "significativa_95": bool(abs(prueba["t"]) > _t_critico_95(max(1, prueba["n"] - 1))),
            "bootstrap": _bootstrap(diferencias),
        }
    return {"por_familia": resumen, "global": global_dif,
            "total_ensayos": len(ensayos),
            "ensayos_fallidos": sum(1 for e in ensayos if not e.get("ok")),
            "ejecuciones_totales": sum(e.get("ejecuciones", 0) for e in ensayos),
            "duracion_total_ms": sum(e.get("duracion_ms", 0) for e in ensayos)}


def _csv(ensayos):
    columnas = ["familia", "semilla", "condicion", "ok", "dev", "reservado",
                "nuevos", "genes", "hash", "ejecuciones", "duracion_ms"]
    lineas = [",".join(columnas)]
    for e in ensayos:
        fila = [str(e.get(col, "")) for col in columnas]
        lineas.append(",".join('"%s"' % v.replace('"', "'") if "," in v else v
                               for v in fila))
    return "\n".join(lineas) + "\n"


def _informe(resumen):
    lineas = ["# Estrés MICELIO — informe automático", "",
              "Ensayos totales: **%d** · fallidos: **%d** · ejecuciones del sandbox: **%d**"
              % (resumen["total_ensayos"], resumen["ensayos_fallidos"],
                 resumen["ejecuciones_totales"]), ""]
    for familia, datos in resumen["por_familia"].items():
        lineas.append("## %s" % familia)
        lineas.append("")
        lineas.append("| condición | n | reservado media | sd | nuevos | ejecuciones | ms |")
        lineas.append("|---|---|---|---|---|---|---|")
        for condicion in CONDICIONES:
            c = datos["condiciones"][condicion]
            lineas.append("| %s | %d | %s | %s | %s | %s | %s |" % (
                condicion, c["n"], c["reservado_media"], c["reservado_sd"],
                c["nuevos_media"], c["ejecuciones_media"], c["duracion_media_ms"]))
        lineas.append("")
        for condicion in ("aleatorio", "reparacion"):
            comp = datos["comparaciones"][condicion]
            lineas.append("- selección vs %s: diferencia media %+.4f · "
                          "t=%.2f (crítico %.2f) · %s · gana/pierde/empata %d/%d/%d"
                          % (condicion, comp["t_pareada"]["media"],
                             comp["t_pareada"]["t"], comp["t_critico_95"],
                             "significativa" if comp["significativa_95"] else "no significativa",
                             comp["gana_seleccion"], comp["pierde_seleccion"],
                             comp["empates"]))
        lineas.append("")
    lineas.append("## Global (ambas familias juntas)")
    lineas.append("")
    for condicion, datos in resumen["global"].items():
        lineas.append("- vs %s: %+.4f · t=%.2f (crítico %.2f) · %s"
                      % (condicion, datos["t_pareada"]["media"],
                         datos["t_pareada"]["t"], datos["t_critico_95"],
                         "significativa" if datos["significativa_95"]
                         else "no significativa"))
    return "\n".join(lineas) + "\n"


def ejecutar(semillas=16, raiz=None):
    marca = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    base = os.path.abspath(raiz or os.path.join(DIR, "ESTRES-%s" % marca))
    shutil.rmtree(base, ignore_errors=True)
    os.makedirs(base, exist_ok=True)
    inicio = time.time()
    ensayos = []
    for familia in ef.FAMILIAS:
        for semilla in range(1, int(semillas) + 1):
            for condicion in CONDICIONES:
                ensayos.append(_ensayo(familia, semilla, condicion))
    duracion = round(time.time() - inicio, 1)
    resumen = _agregar(ensayos)
    resumen["duracion_real_s"] = duracion
    resumen["diseno"] = {"familias": list(ef.FAMILIAS), "semillas": int(semillas),
                         "condiciones": list(CONDICIONES),
                         "generaciones": GENERACIONES, "mutantes": MUTANTES}
    with open(os.path.join(base, "ensayos.jsonl"), "w", encoding="utf-8") as handle:
        for ensayo in ensayos:
            handle.write(json.dumps(ensayo, ensure_ascii=False) + "\n")
    with open(os.path.join(base, "resumen.json"), "w", encoding="utf-8") as handle:
        json.dump(resumen, handle, indent=2, ensure_ascii=False)
    with open(os.path.join(base, "ensayos.csv"), "w", encoding="utf-8") as handle:
        handle.write(_csv(ensayos))
    with open(os.path.join(base, "informe.md"), "w", encoding="utf-8") as handle:
        handle.write(_informe(resumen))
    print("estres: %d ensayos (%d fallidos) · %d ejecuciones sandbox · %.1fs" % (
        resumen["total_ensayos"], resumen["ensayos_fallidos"],
        resumen["ejecuciones_totales"], duracion), flush=True)
    for familia, datos in resumen["por_familia"].items():
        comp = datos["comparaciones"]["aleatorio"]
        print("  %-10s sel=%.3f aleat=%.3f repar=%.3f | vs aleatorio: %+.3f t=%.2f %s" % (
            familia,
            datos["condiciones"]["seleccion"]["reservado_media"] or 0,
            datos["condiciones"]["aleatorio"]["reservado_media"] or 0,
            datos["condiciones"]["reparacion"]["reservado_media"] or 0,
            comp["t_pareada"]["media"], comp["t_pareada"]["t"],
            "sig" if comp["significativa_95"] else "no sig"), flush=True)
    print("evidencia: %s" % base, flush=True)
    return resumen


def main(argv=None):
    parser = argparse.ArgumentParser(description="Estrés a escala con análisis")
    parser.add_argument("--semillas", type=int, default=16)
    parser.add_argument("--salida", default=None)
    args = parser.parse_args(argv)
    ejecutar(args.semillas, args.salida)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
