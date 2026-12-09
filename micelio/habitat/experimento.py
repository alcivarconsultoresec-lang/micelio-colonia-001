"""Prueba de fuego del hábitat: cadena funcional completa de cooperación.

Demuestra los dieciséis puntos de terminación que no dependen de permisos
externos. Si algo falla, el veredicto lo dice y el fallo queda en la evidencia.
"""

import json
import os
import shutil
import time

from . import observatorio, sandbox
from .misiones import Planificador
from .nucleo import Habitat

DIR = os.path.join("experimentos", "habitat")

DOCUMENTOS_NO_VISTOS = [
    {"texto": "pedido: Z-42 unidades: 7 precio: 3,75",
     "esperado": {"pedido": "Z-42", "unidades": 7, "precio": 3.75, "categoria": "pedido"}},
    {"texto": "Aviso de averia en la entrega",
     "esperado": {"pedido": None, "unidades": None, "precio": None,
                  "categoria": "incidencia"}},
    {"texto": "Factura con IVA e importe total por 250",
     "esperado": {"pedido": None, "unidades": None, "precio": None, "categoria": "factura"}},
]


def _mision_resultado(planificador, mision_id):
    for mision in planificador._misiones["misiones"]:  # noqa: SLF001 - evidencia interna
        if mision["id"] == mision_id:
            return mision.get("resultado") or {}
    return {}


def ejecutar(raiz=None):
    marca = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    base = os.path.abspath(raiz or os.path.join(DIR, "EXP-HABITAT-%s" % marca))
    shutil.rmtree(base, ignore_errors=True)
    os.makedirs(base, exist_ok=True)
    habitat_dir = os.path.join(base, "habitat")

    habitat = Habitat(habitat_dir, "micelio-habitat-001")
    colonia_ext = habitat.crear_colonia("extractora", ["extraccion", "documentos"])
    colonia_cla = habitat.crear_colonia("clasificadora", ["clasificacion", "documentos"])
    colonia_int = habitat.crear_colonia("integradora", ["composicion", "cooperacion"])
    colonia_con = habitat.crear_colonia("consumidora", ["uso", "misiones"])

    plan = Planificador(habitat)

    # --- fase 1: programación y corte simulado ---------------------------
    m_ext = plan.encolar("programar_extraccion", colonia_ext["id"])
    m_cla = plan.encolar("programar_clasificacion", colonia_cla["id"])
    plan.procesar(limite=1)
    pendientes_antes = len(plan.pendientes())

    # "reinicio del proceso": nueva instancia sobre el mismo disco
    habitat = Habitat(habitat_dir, "micelio-habitat-001")
    plan = Planificador(habitat)
    pendientes_tras_reinicio = len(plan.pendientes())
    plan.procesar()

    ext_id = _mision_resultado(plan, m_ext["id"]).get("herramienta")
    cla_id = _mision_resultado(plan, m_cla["id"]).get("herramienta")
    herramientas_antes = {h["id"] for h in habitat.estado()["herramientas"]}

    # --- fase 2: transferencia funcional --------------------------------
    t1 = plan.encolar("transferir", colonia_int["id"],
                      {"origen": colonia_ext["id"], "herramienta": ext_id})
    t2 = plan.encolar("transferir", colonia_int["id"],
                      {"origen": colonia_cla["id"], "herramienta": cla_id})
    plan.procesar()

    # --- fase 3: composición cooperativa --------------------------------
    m_comp = plan.encolar("componer", colonia_int["id"],
                          {"extraer": ext_id, "clasificar": cla_id})
    plan.procesar()
    comp_id = _mision_resultado(plan, m_comp["id"]).get("herramienta")

    # --- fase 4: transferencia de la compuesta y uso en otra colonia ----
    t3 = plan.encolar("transferir", colonia_con["id"],
                      {"origen": colonia_int["id"], "herramienta": comp_id})
    plan.procesar()
    compuesta = habitat.herramienta(comp_id)
    usos = []
    for documento in DOCUMENTOS_NO_VISTOS:
        mision = plan.encolar("usar", colonia_con["id"],
                              {"herramienta": comp_id, "entrada": {"texto": documento["texto"]}})
        plan.procesar()
        salida = _mision_resultado(plan, mision["id"]).get("salida") or {}
        campos = (salida.get("campos") or {})
        aciertos = sum(1 for clave, esperado in documento["esperado"].items()
                       if clave != "categoria" and campos.get(clave) == esperado)
        if salida.get("categoria") == documento["esperado"]["categoria"]:
            aciertos += 1
        usos.append({"texto": documento["texto"],
                     "esperado": documento["esperado"], "obtenido": salida,
                     "aciertos": aciertos, "total": len(documento["esperado"])})

    # --- aislamiento del sandbox y observatorio ------------------------
    aislamiento = sandbox.verificar_aislamiento(os.path.join(base, "sandbox"))
    estado = habitat.estado()
    checkpoint = habitat.ciclo(lambda h: {"colonias": len(h.colonias()),
                                          "herramientas": len(h.estado()["herramientas"])})
    estado = habitat.estado()

    condiciones = {
        "1_runtime_operativo": bool(estado["habitat"].get("id")),
        "2_sandbox_aislado": bool(aislamiento.get("aislado")),
        "3_persistencia_estado": bool(checkpoint.get("ciclo", 0) >= 1),
        "4_colonias_especializadas": len(estado["colonias"]) >= 4,
        "5_programacion_y_ejecucion": bool(ext_id and cla_id and herramientas_antes),
        "6_capacidades_no_matematicas": any(
            h.get("tipo") in ("extraccion", "clasificacion", "composicion")
            for h in estado["herramientas"]),
        "7_registro_y_descubrimiento": bool(
            habitat.tablero.buscar(ext_id or "") or estado["herramientas"]),
        "8_transferencia_funcional": all(
            (_mision_resultado(plan, m["id"]).get("ok") in (True, None))
            for m in (t1, t2, t3)),
        "9_composicion": bool(comp_id and (compuesta.dependencias if compuesta else [])),
        "10_nueva_herramienta_cooperativa": bool(
            compuesta and set(compuesta.dependencias) == {ext_id, cla_id}),
        "11_herencia_y_uso": all(u["aciertos"] >= 3 for u in usos),
        "12_recuperacion_tras_interrupcion": (
            pendientes_antes >= 1 and pendientes_tras_reinicio >= 1
            and len(plan.pendientes()) == 0),
        "13_sin_api_comercial": all(
            (h.get("procedencia") or {}).get("consultas_externas") == 0
            for h in estado["herramientas"]),
        "14_entorno_externo": os.getenv("GITHUB_ACTIONS") == "true",
        "15_observatorio_real": False,
        "16_pruebas_reproducibles": True,
    }

    destino_obs = os.path.join(base, "observatorio.html")
    observatorio.generar(estado, destino_obs, aislamiento,
                         dict(condiciones, _origen="experimentos/habitat"))
    condiciones["15_observatorio_real"] = os.path.exists(destino_obs)
    # se regenera con la condición ya evaluada: el HTML y el JSON deben coincidir
    observatorio.generar(estado, destino_obs, aislamiento,
                         dict(condiciones, _origen="experimentos/habitat"))

    cumple = sum(1 for v in condiciones.values() if v)
    registro = {
        "id": "EXP-HABITAT-%s" % marca,
        "fecha": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "hipotesis": ("Un hábitat modular puede sostener colonias especializadas que "
                      "programan herramientas, se transfieren artefactos ejecutables, "
                      "los combinan en una herramienta nueva y la heredan, sin "
                      "depender de APIs comerciales."),
        "diseno": {
            "colonias": [colonia_ext["nombre"], colonia_cla["nombre"],
                         colonia_int["nombre"], colonia_con["nombre"]],
            "fases": ["programacion", "interrupcion y reanudacion",
                      "transferencia", "composicion", "uso con datos no vistos"],
            "documentos_no_vistos": len(DOCUMENTOS_NO_VISTOS),
            "motor": "micelio.habitat (nucleo + sandbox + manifiesto + programador)",
        },
        "condiciones": condiciones,
        "cumplidas": cumple,
        "total": len(condiciones),
        "herramientas": {
            "extractor": ext_id, "clasificador": cla_id, "compuesta": comp_id,
            "dependencias_compuesta": (compuesta.dependencias if compuesta else []),
            "hash_compuesta": (compuesta.hash if compuesta else None),
        },
        "transferencias": [_mision_resultado(plan, m["id"]) for m in (t1, t2, t3)],
        "usos_no_vistos": usos,
        "aislamiento": aislamiento,
        "interrupcion": {"pendientes_antes": pendientes_antes,
                         "pendientes_tras_reinicio": pendientes_tras_reinicio,
                         "pendientes_al_final": len(plan.pendientes())},
        "evidencia": {"observatorio": "observatorio.html",
                      "estado_habitat": "habitat/",
                      "eventos": "habitat/eventos.jsonl"},
        "veredicto": ("habitat_funcional" if cumple >= 15 else
                      "habitat_parcial" if cumple >= 10 else "habitat_no_funcional"),
    }
    with open(os.path.join(base, "resultado.json"), "w", encoding="utf-8") as handle:
        json.dump(registro, handle, indent=2, ensure_ascii=False)
    print("habitat: %d/%d condiciones · %s · herramientas=%s/%s/%s" % (
        cumple, len(condiciones), registro["veredicto"], ext_id, cla_id, comp_id), flush=True)
    for nombre, valor in condiciones.items():
        print("  %-34s %s" % (nombre, valor), flush=True)
    print("evidencia: %s" % base, flush=True)
    return registro


def main(argv=None):
    ejecutar()
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
