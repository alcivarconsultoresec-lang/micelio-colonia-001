"""Experimento: capacidad cognitiva dentro del motor real de colonización.

Responde la pregunta de la auditoría: ¿una colonia descendiente resuelve lo que
su antecesora no podía, sin nueva consulta externa?

Diseño (todo con el motor real de ``colonizacion``):

1. **Ancestros**: hábitat cognitivo con esporas sin capacidad. Aptitud = control
   ingenuo de la familia (≈0).
2. **Descendientes**: misma configuración; la capacidad adquirida se inyecta en la
   mejor espora del hábitat en la generación indicada. A partir de ahí se hereda.
3. **Interrupción**: la corrida de descendientes se corta por tiempo, se guarda el
   estado y se reanuda con ``reanudar``. La capacidad debe sobrevivir.
4. **Transferencia**: se cuentan las esporas de colonias vecinas que portan la
   capacidad cognitiva.

Evidencia: ``experimentos/cognitivo/EXP-COGNITIVO-<ts>/resultado.json``.
"""

import json
import os
import time

from . import colonizacion

BASE = os.path.join("experimentos", "cognitivo")


def _capacidad_seleccionada(familia, raiz=os.path.join("experimentos", "cognitivas")):
    """Id de la ultima capacidad seleccionada de la familia (o None)."""
    if not os.path.isdir(raiz):
        return None
    candidatos = []
    for nombre in os.listdir(raiz):
        archivo = os.path.join(raiz, nombre, "capacidad.json")
        if not os.path.exists(archivo):
            continue
        try:
            with open(archivo, "r", encoding="utf-8") as handle:
                datos = json.load(handle)
        except (OSError, json.JSONDecodeError):
            continue
        if datos.get("familia") != familia:
            continue
        if not (datos.get("utilidad") or {}).get("seleccionada"):
            continue
        candidatos.append((datos.get("procedencia", {}).get("fecha") or "", datos.get("id")))
    return sorted(candidatos)[-1][1] if candidatos else None


def _config(base, **cambios):
    config = {
        "generaciones": 10,
        "tamano_colonia": 8,
        "max_colonias": 40,
        "habitat_inicial": "cruce",
        "seed": 2026,
        "reanudar": False,
        "dispersion_predictiva": False,
        "umbral_dispersion": 0.45,
        "max_segundos": 0,
        "novedad_cada": 0,
        "cognitivo": True,
        "seleccion_intra": True,
        "cognitivo_familia": "unidades",
        "capacidad": None,
        "inyectar_en": 2,
        "herramientas": False,
        "umbral_herramienta": 0.10,
        "cuota_linaje": 0.0,
        "mundo_abierto": False,
        "perturbacion_cada": 0,
        "perturbacion_tareas": 2,
        "diversidad": 0.6,
        "capacidades": True,
        "usar_capacidades": True,
    }
    config.update(cambios)
    return config


def _estado(base):
    with open(os.path.join(base, "estado.json"), "r", encoding="utf-8") as handle:
        return json.load(handle)


def _metricas(estado):
    historia = estado.get("historia") or []
    cog = [h.get("cognitivo") or {} for h in historia]
    aptitudes = [c.get("aptitud") for c in cog if c]
    esporas = [c.get("esporas_con_capacidad", 0) for c in cog if c]
    transferidas = [c.get("transferidas", 0) for c in cog if c]
    return {
        "generacion": estado.get("generacion"),
        "colonias": len(estado.get("colonias") or []),
        "aptitud_cognitiva_maxima": round(max(aptitudes), 6) if aptitudes else None,
        "aptitud_cognitiva_serie": aptitudes,
        "esporas_con_capacidad": max(esporas) if esporas else 0,
        "transferidas_a_vecinas": max(transferidas) if transferidas else 0,
        "capacidad_inyectada": estado.get("capacidad_inyectada"),
        "generaciones_con_capacidad": sum(1 for n in esporas if n > 0),
        "fraccion_final_portadoras": _fraccion_final(estado),
    }


def _fraccion_final(estado):
    colonias = [c for c in estado.get("colonias") or []
                if c.get("habitat") == "cognitivo"]
    esporas = [e for c in colonias for e in c.get("esporas") or []]
    if not esporas:
        return 0.0
    portadoras = sum(1 for e in esporas
                     if any(str(x).startswith("cognitiva:") for x in (e.get("capacidades") or [])))
    return round(portadoras / len(esporas), 6)


def ejecutar(familia="unidades", capacidad=None, generaciones=10, inyectar_en=2,
             raiz=BASE):
    """Corre las tres fases y devuelve el registro con veredicto."""
    os.makedirs(raiz, exist_ok=True)
    if capacidad is None:
        capacidad = _capacidad_seleccionada(familia)
        if capacidad:
            print("capacidad seleccionada automaticamente: %s" % capacidad, flush=True)
    base_anc = os.path.join(raiz, "ancestros")
    base_desc = os.path.join(raiz, "descendientes")
    base_corte = os.path.join(raiz, "interrupcion")

    # 1) Ancestros: sin capacidad
    for carpeta in (base_anc, base_desc, base_corte):
        if os.path.isdir(carpeta):
            for nombre in os.listdir(carpeta):
                if nombre.endswith(".json") or nombre.endswith(".log"):
                    os.unlink(os.path.join(carpeta, nombre))
    colonizacion.ejecutar(_config(base_anc, generaciones=generaciones), base=base_anc)
    estado_anc = _estado(base_anc)
    met_anc = _metricas(estado_anc)

    # 2a) Control: capacidad inyectada SIN seleccion intra-colonia
    base_control = os.path.join(raiz, "sin_seleccion")
    if os.path.isdir(base_control):
        for nombre in os.listdir(base_control):
            if nombre.endswith(".json") or nombre.endswith(".log"):
                os.unlink(os.path.join(base_control, nombre))
    colonizacion.ejecutar(_config(base_control, generaciones=generaciones,
                                  capacidad=capacidad, inyectar_en=inyectar_en,
                                  seleccion_intra=False), base=base_control)
    met_control = _metricas(_estado(base_control))

    # 2b) Descendientes: capacidad inyectada CON seleccion intra-colonia
    colonizacion.ejecutar(_config(base_desc, generaciones=generaciones,
                                  capacidad=capacidad, inyectar_en=inyectar_en),
                          base=base_desc)
    estado_desc = _estado(base_desc)
    met_desc = _metricas(estado_desc)

    # 3) Interrupción: corte por tiempo y reanudación
    colonizacion.ejecutar(_config(base_corte, generaciones=generaciones,
                                  capacidad=capacidad, inyectar_en=inyectar_en,
                                  max_segundos=2.5), base=base_corte)
    met_corte = _metricas(_estado(base_corte))
    colonizacion.ejecutar(_config(base_corte, generaciones=generaciones,
                                  capacidad=capacidad, inyectar_en=inyectar_en,
                                  reanudar=True), base=base_corte)
    met_reanudado = _metricas(_estado(base_corte))

    condiciones = {
        "ancestros_sin_capacidad": met_anc["esporas_con_capacidad"] == 0,
        "descendientes_con_capacidad": met_desc["esporas_con_capacidad"] > 0,
        "mejora_sobre_ancestros": (
            (met_desc["aptitud_cognitiva_maxima"] or 0.0)
            - (met_anc["aptitud_cognitiva_maxima"] or 0.0)),
        "fijacion_con_seleccion": met_desc["fraccion_final_portadoras"],
        "fijacion_sin_seleccion": met_control["fraccion_final_portadoras"],
        "transferencia_a_vecinas": met_desc["transferidas_a_vecinas"],
        "interrupcion_guardada": met_corte["generacion"] is not None,
        "capacidad_sobrevive_reinicio": (
            met_reanudado["esporas_con_capacidad"] > 0),
        "aptitud_tras_reinicio": met_reanudado["aptitud_cognitiva_maxima"],
    }
    cumple = (condiciones["ancestros_sin_capacidad"]
              and condiciones["descendientes_con_capacidad"]
              and condiciones["mejora_sobre_ancestros"] > 0.5
              and condiciones["fijacion_con_seleccion"] >= 0.9
              and condiciones["fijacion_con_seleccion"] > condiciones["fijacion_sin_seleccion"]
              and condiciones["capacidad_sobrevive_reinicio"])

    registro = {
        "id": "EXP-COGNITIVO-%s" % time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()),
        "fecha": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "hipotesis": ("Una colonia descendiente resuelve tareas cognitivas que su "
                      "antecesora no resolvia, gracias a una capacidad heredada y "
                      "sin volver a consultar al proveedor."),
        "diseno": {"familia": familia, "capacidad": capacidad,
                   "generaciones": generaciones, "inyectar_en": inyectar_en,
                   "motor": "micelio.colonizacion con habitat cognitivo"},
        "fases": {"ancestros": met_anc, "sin_seleccion": met_control,
                  "descendientes": met_desc,
                  "interrupcion": met_corte, "reanudado": met_reanudado},
        "condiciones": condiciones,
        "veredicto": ("capacidad_fijada_por_seleccion" if cumple else "no_demostrada"),
        "decision": ("CONSERVAR: la seleccion intra-colonia fija la capacidad heredada, "
                     "que se usa en el motor real y sobrevive a la interrupcion." if cumple else
                     "NO CONSERVAR: alguna condicion no se cumple."),
    }
    destino = os.path.join(raiz, registro["id"])
    os.makedirs(destino, exist_ok=True)
    with open(os.path.join(destino, "resultado.json"), "w", encoding="utf-8") as handle:
        json.dump(registro, handle, indent=2, ensure_ascii=False)
    print("cognitivo: ancestros=%.4f descendientes=%.4f transferidas=%d "
          "reinicio=%s veredicto=%s" % (
              condiciones["mejora_sobre_ancestros"] + (met_anc["aptitud_cognitiva_maxima"] or 0.0),
              met_desc["aptitud_cognitiva_maxima"] or 0.0,
              condiciones["transferencia_a_vecinas"],
              condiciones["capacidad_sobrevive_reinicio"], registro["veredicto"]), flush=True)
    print("evidencia: %s" % destino, flush=True)
    return registro


def main(argv=None):
    import argparse

    parser = argparse.ArgumentParser(description="Experimento cognitivo en el motor real")
    parser.add_argument("--familia", default="unidades")
    parser.add_argument("--capacidad", default=None)
    parser.add_argument("--generaciones", type=int, default=10)
    parser.add_argument("--inyectar-en", type=int, default=2)
    args = parser.parse_args(argv)
    ejecutar(args.familia, args.capacidad, args.generaciones, args.inyectar_en)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
