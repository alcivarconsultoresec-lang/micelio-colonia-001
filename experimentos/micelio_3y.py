"""MICELIO-3Y: simulación ecológica de tres años sobre el motor real.

Misión: mantener y expandir una red de comunidades que resuelve desafíos
cambiantes, desarrolla capacidades, intercambia conocimiento y sobrevive a
perturbaciones. Los resultados salen del estado y del historial del motor.

Nota de honestidad: las tareas actuales representan capacidades cognitivas
(clasificar, estimar, planificar, optimizar, etc.). Este experimento NO simula
todavía inventarios físicos, agua, alimentos ni energía.
"""
import argparse
import json
import os
import time
from datetime import datetime, timezone

from micelio import colonizacion
from micelio.habitat import programador

DIAS_POR_ANO = 365
GENERACIONES_POR_DIA = 24
ANOS = 3
GENERACIONES_OBJETIVO = DIAS_POR_ANO * GENERACIONES_POR_DIA * ANOS
LIMITE_COLONIAS_SEGURIDAD = 512
LIMITE_HABITATS_SEGURIDAD = 256

BRAZOS = (
    {"id": "A_aislamiento", "nombre": "A · colonias aisladas",
     "cooperacion_ecologica": False, "herramientas": False},
    {"id": "B_cooperacion", "nombre": "B · cooperación ecológica",
     "cooperacion_ecologica": True, "herramientas": False},
    {"id": "C_cooperacion_herramientas", "nombre": "C · cooperación + transferencia",
     "cooperacion_ecologica": True, "herramientas": True},
)

MISION = {
    "nombre": "MICELIO · Red de comunidades resilientes",
    "duracion": {"anos": ANOS, "dias": DIAS_POR_ANO * ANOS,
                 "generaciones_por_dia": GENERACIONES_POR_DIA,
                 "generaciones_objetivo": GENERACIONES_OBJETIVO},
    "objetivo": [
        "mantener comunidades vivas y funcionales",
        "expandirse hacia nuevos hábitats cuando exista capacidad de colonización",
        "adquirir y especializar capacidades ante desafíos cambiantes",
        "intercambiar capacidades y medir si la cooperación aporta ventajas",
        "resistir extinciones locales y perturbaciones del entorno",
    ],
    "frecuencia_cooperacion_dias": 30,
    "mediciones": [
        "colonias vivas, fundaciones, extinciones y hábitats",
        "aptitud y especialización por linaje",
        "capacidades, necesidades y transferencias ecológicas",
        "tareas nuevas y catálogo de herramientas/capacidades",
    ],
    "limite_ecologico_colonias": 0,
    "fusibles_operativos": {
        "max_colonias": LIMITE_COLONIAS_SEGURIDAD,
        "max_habitats": LIMITE_HABITATS_SEGURIDAD,
        "max_tareas_mundo": 400,
    },
    "representacion_y_limites": (
        "Las tareas representan clasificación, ordenamiento, estimación, "
        "agrupamiento, optimización, detección de anomalías, secuenciación, "
        "presupuesto, estabilidad, planificación y cooperación. No se modelan "
        "aún inventarios físicos, agua, alimentos, energía ni rutas logísticas."
    ),
}


def _escribir(path, data):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, path)


def _leer_jsonl(path):
    if not os.path.isfile(path):
        return []
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    return rows


def _hitos_anuales(historial, generaciones_por_dia=GENERACIONES_POR_DIA):
    hitos = []
    max_gen = max((int(x.get("generacion", 0)) for x in historial), default=0)
    for ano in range(1, ANOS + 1):
        gen = ano * DIAS_POR_ANO * generaciones_por_dia
        if gen > max_gen:
            continue
        fila = next((x for x in reversed(historial)
                     if int(x.get("generacion", 0)) <= gen), None)
        if fila is None:
            continue
        previas = [x for x in historial if int(x.get("generacion", 0)) <= gen]
        hitos.append({
            "ano": ano, "generacion": int(fila["generacion"]),
            "colonias_vivas": int(fila.get("colonias", 0)),
            "habitats_ocupados": len(fila.get("habitats_ocupados") or []),
            "fundaciones_acumuladas": sum(int(x.get("fundaciones", 0)) for x in previas),
            "extinciones_acumuladas": sum(int(x.get("extinciones", 0)) for x in previas),
            "transferencias_ecologicas_acumuladas": sum(
                int(x.get("transferencias_ecologicas", 0)) for x in previas),
            "tareas_mundo": int(fila.get("tareas_mundo", 0)),
            "aptitud_media": fila.get("aptitud_media"),
            "especializacion": fila.get("especializacion"),
        })
    return hitos


def _resumir_eventos_ecologicos(base):
    path = os.path.join(base, "habitat", "eventos.jsonl")
    conteos = {}
    transferencias = []
    if not os.path.isfile(path):
        return {"conteos_eventos": conteos, "transferencias_validadas": 0,
                "ultimas_transferencias": []}
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                evento = json.loads(line)
            except json.JSONDecodeError:
                continue
            tipo = evento.get("tipo", "sin_tipo")
            conteos[tipo] = conteos.get(tipo, 0) + 1
            datos = evento.get("datos") or {}
            if tipo == "transferencia_ecologica_validada" and datos.get("aceptada"):
                transferencias.append({
                    "generacion": datos.get("generacion"),
                    "capacidad": datos.get("capacidad"),
                    "desde": datos.get("desde"), "hacia": datos.get("hacia"),
                    "holdout_donante": datos.get("score_holdout_donante"),
                    "holdout_receptora": datos.get("score_holdout_receptora"),
                })
    return {"conteos_eventos": conteos,
            "transferencias_validadas": len(transferencias),
            "ultimas_transferencias": transferencias[-30:]}


def _catalogo_colonias(estado):
    salida = []
    for colonia in estado.get("colonias") or []:
        esporas = colonia.get("esporas") or []
        campeon = max(esporas, key=lambda e: e.get("aptitud", 0.0)) if esporas else {}
        salida.append({
            "colonia": colonia.get("id"), "habitat": colonia.get("habitat"),
            "linaje": colonia.get("linaje_id"), "aptitud": colonia.get("aptitud"),
            "aptitud_holdout": colonia.get("aptitud_holdout"),
            "esporas": len(esporas),
            "capacidades_del_campeon": sorted(campeon.get("capacidades") or []),
        })
    return salida


def _verificar_composicion_control():
    """Verifica composición ejecutable ya existente; no la atribuye a la evolución."""
    extractor = programador.programar_extractor("control-composicion")
    clasificador = programador.programar_clasificador("control-composicion")
    compuesta = programador.componer("control-composicion", extractor, clasificador)
    return {
        "origen": "micelio.habitat.programador",
        "atribucion": "control independiente; no demuestra que las colonias la hayan inventado",
        "herramienta": compuesta.id,
        "dependencias": list(compuesta.dependencias),
        "hash": compuesta.hash,
        "verificacion": compuesta.verificar(),
    }


def ejecutar(dias=1095, generaciones_por_dia=24, semilla=20261216,
             salida=".runs/micelio-3y", brazos="todos"):
    if not 1 <= dias <= 1095:
        raise ValueError("dias debe estar entre 1 y 1095")
    if not 1 <= generaciones_por_dia <= 24:
        raise ValueError("generaciones_por_dia debe estar entre 1 y 24")
    total = dias * generaciones_por_dia
    seleccion = BRAZOS if brazos == "todos" else tuple(
        b for b in BRAZOS if b["id"] == brazos)
    if not seleccion:
        raise ValueError("brazo desconocido: " + brazos)
    os.makedirs(salida, exist_ok=True)
    _escribir(os.path.join(salida, "mision.json"), {
        **MISION, "duracion": {**MISION["duracion"], "anos": round(dias / DIAS_POR_ANO, 3),
                               "dias": dias, "generaciones_por_dia": generaciones_por_dia,
                               "generaciones_objetivo": total},
        "semilla": semilla, "brazos": list(seleccion),
    })
    resultados = []
    for brazo in seleccion:
        base = os.path.join(salida, brazo["id"])
        config = {
            "generaciones": total,
            "tamano_colonia": 8,
            "max_colonias": 0,
            "max_colonias_seguridad": LIMITE_COLONIAS_SEGURIDAD,
            "max_espacios_seguridad": LIMITE_HABITATS_SEGURIDAD,
            "habitat_inicial": "cuenca",
            "seed": semilla,
            "reanudar": False,
            "capacidades": True,
            "mundo_abierto": True,
            "seleccion_intra": True,
            "diversidad": 0.6,
            "cooperacion_ecologica": brazo["cooperacion_ecologica"],
            "cooperacion_cada": MISION["frecuencia_cooperacion_dias"] * GENERACIONES_POR_DIA,
            "checkpoint_cada": GENERACIONES_POR_DIA,
            "log_cada": GENERACIONES_POR_DIA,
            "especializacion_cada": GENERACIONES_POR_DIA,
            "herramientas": brazo["herramientas"],
            "umbral_cooperacion": 0.35,
            "umbral_herramienta": 0.10,
            "perturbacion_cada": 120,
            "perturbacion_tareas": 2,
        }
        inicio = time.monotonic()
        resumen = colonizacion.ejecutar(config, base=base)
        estado_path = os.path.join(base, "estado.json")
        with open(estado_path, encoding="utf-8") as f:
            estado = json.load(f)
        historial = _leer_jsonl(os.path.join(base, "historial.jsonl"))
        hitos = _hitos_anuales(historial, generaciones_por_dia)
        resultado = {
            "brazo": brazo["id"], "nombre": brazo["nombre"],
            "estado": "completado" if resumen["generaciones"] == total else "incompleto",
            "generaciones_objetivo": total,
            "generaciones_alcanzadas": resumen["generaciones"],
            "colonias_vivas_finales": resumen["colonias_vivas"],
            "habitats_ocupados_finales": len(resumen["habitats_ocupados"]),
            "habitats_totales": resumen["habitats_totales"],
            "fundaciones_acumuladas": resumen["colonias_fundadas"],
            "extinciones_acumuladas": resumen["extinciones"],
            "transferencias_ecologicas_acumuladas": resumen["transferencias_ecologicas"],
            "necesidades_ecologicas_acumuladas": resumen["necesidades_ecologicas"],
            "catalogo_capacidades": int(historial[-1].get("catalogo_herramientas", 0)) if historial else 0,
            "catalogo_herramientas": [
                {"capacidad": nombre, **datos}
                for nombre, datos in sorted((estado.get("herramientas") or {}).items())],
            "colonias_y_capacidades": _catalogo_colonias(estado),
            "eventos_cooperacion": _resumir_eventos_ecologicos(base),
            "tareas_mundo_finales": len(estado.get("mundo") or []),
            "aptitud_media_final": resumen["aptitud_media_final"],
            "hitos_anuales": hitos,
            "fusible_colonias_alcanzado": resumen["colonias_vivas"] >= LIMITE_COLONIAS_SEGURIDAD,
            "fusible_habitats_alcanzado": resumen["habitats_totales"] >= LIMITE_HABITATS_SEGURIDAD,
            "duracion_real_s": round(time.monotonic() - inicio, 3),
            "ruta_estado": estado_path,
        }
        _escribir(os.path.join(base, "resultado.json"), resultado)
        resultados.append(resultado)
    informe = {
        "experimento": "MICELIO-3Y",
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "mision": MISION["nombre"],
        "dias_virtuales": dias,
        "generaciones_por_dia": generaciones_por_dia,
        "generaciones_objetivo_por_brazo": total,
        "limite_ecologico_colonias": 0,
        "fusibles_operativos": MISION["fusibles_operativos"],
        "resultados": resultados,
        "control_composicion_herramientas": _verificar_composicion_control(),
        "advertencia": MISION["representacion_y_limites"],
    }
    _escribir(os.path.join(salida, "informe.json"), informe)
    lineas = [
        "# MICELIO · Simulación de tres años", "",
        f"- Días virtuales: **{dias}**",
        f"- Generaciones por día: **{generaciones_por_dia}**",
        f"- Generaciones por brazo: **{total:,}**",
        "- Límite ecológico de colonias: **sin límite configurado (0)**",
        f"- Ronda de cooperación: **cada {MISION['frecuencia_cooperacion_dias']} días virtuales**",
        f"- Fusible operativo: {LIMITE_COLONIAS_SEGURIDAD} colonias / {LIMITE_HABITATS_SEGURIDAD} hábitats",
        "", "## Misión", MISION["nombre"], "",
        "Mantener y expandir comunidades que resuelven desafíos cambiantes, adquieren capacidades, cooperan y sobreviven a perturbaciones.",
        "", "## Resultados", "",
        "| Brazo | Generaciones | Colonias vivas | Hábitats | Fundaciones | Extinciones | Transferencias | Aptitud final |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in resultados:
        lineas.append("| %s | %s | %s | %s | %s | %s | %s | %s |" % (
            r["nombre"], r["generaciones_alcanzadas"], r["colonias_vivas_finales"],
            r["habitats_ocupados_finales"], r["fundaciones_acumuladas"],
            r["extinciones_acumuladas"], r["transferencias_ecologicas_acumuladas"],
            r["aptitud_media_final"]))
    lineas += [
        "", "## Hitos por año", "",
        "Los hitos se derivan del historial del motor, no de una narración inventada.", "",
    ]
    for r in resultados:
        lineas += [f"### {r['nombre']}", "", "| Año | Colonias | Hábitats | Fundaciones acumuladas | Extinciones acumuladas | Transferencias acumuladas | Aptitud |",
                   "|---:|---:|---:|---:|---:|---:|---:|"]
        for h in r["hitos_anuales"]:
            lineas.append("| {ano} | {colonias_vivas} | {habitats_ocupados} | {fundaciones_acumuladas} | {extinciones_acumuladas} | {transferencias_ecologicas_acumuladas} | {aptitud_media} |".format(**h))
        lineas += ["", "**Capacidades/herramientas registradas**", "",
                   "| Capacidad | Exportaciones | Ganancia media | Hábitats |",
                   "|---|---:|---:|---|"]
        for h in r["catalogo_herramientas"]:
            lineas.append("| {capacidad} | {exportaciones} | {ganancia_media} | {espacios} |".format(**h))
        if not r["catalogo_herramientas"]:
            lineas.append("| Sin exportaciones registradas | 0 | — | — |")
        lineas += ["", "**Colonias vivas y repertorio del campeón**", "",
                   "| Colonia | Hábitat | Linaje | Aptitud | Capacidades |",
                   "|---|---|---|---:|---|"]
        for c in r["colonias_y_capacidades"][:30]:
            lineas.append("| {colonia} | {habitat} | {linaje} | {aptitud} | {capacidades_del_campeon} |".format(**c))
        if len(r["colonias_y_capacidades"]) > 30:
            lineas.append(f"| … | … | … | … | {len(r['colonias_y_capacidades']) - 30} colonias adicionales en informe.json |")
        lineas.append("")
    lineas += [
        "## Límite de interpretación", "",
        MISION["representacion_y_limites"],
        "La composición ejecutable se verifica como control independiente y no se atribuye a la evolución de las colonias.",
        "Los brazos comparten semilla, horizonte y fusibles. Los resultados comparan mecanismos del motor, no prueban uptime físico de tres años.",
    ]
    with open(os.path.join(salida, "informe.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lineas) + "\n")
    print(json.dumps(informe, indent=2, ensure_ascii=False))
    return informe


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dias", type=int, default=1095)
    p.add_argument("--generaciones-por-dia", type=int, default=24)
    p.add_argument("--semilla", type=int, default=20261216)
    p.add_argument("--salida", default=".runs/micelio-3y")
    p.add_argument("--brazo", default="todos",
                   choices=["todos"] + [b["id"] for b in BRAZOS])
    a = p.parse_args(argv)
    ejecutar(a.dias, a.generaciones_por_dia, a.semilla, a.salida, a.brazo)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
