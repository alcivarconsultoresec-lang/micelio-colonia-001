"""Experimento: composición EMERGENTE de capacidades.

A diferencia de la composición guiada (plantilla fija), aquí la colonia:

1. descubre en el tablero capacidades que no posee,
2. deduce compatibilidad **solo con los manifiestos** (contratos de entrada/salida),
3. sintetiza un pipeline nuevo para el par descubierto,
4. genera sus propias pruebas con las entradas de la primera herramienta,
5. lo registra, lo publica y lo transfiere a otra colonia que lo ejecuta,
6. lo usa con documentos no vistos durante la síntesis.

Solo un par es compatible con datos compartidos; el resto se rechaza.
"""

import json
import os
import shutil
import time

from . import programador
from .manifiesto import Herramienta
from .misiones import Planificador
from .nucleo import Habitat

DIR = os.path.join("experimentos", "habitat")
DOCUMENTOS = [
    {"texto": "pedido: E-9 unidades: 12 precio: 8,25", "pedido": "E-9"},
    {"texto": "pedido: H-3 unidades: 1", "pedido": "H-3"},
]


def _registro(habitat):
    salida = []
    for nombre in sorted(os.listdir(habitat.rutas["herramientas"])):
        if nombre.endswith(".json"):
            salida.append(Herramienta.cargar(
                os.path.join(habitat.rutas["herramientas"], nombre)))
    return salida


def ejecutar(raiz=None):
    marca = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    base = os.path.abspath(raiz or os.path.join(DIR, "EXP-EMERGENTE-%s" % marca))
    shutil.rmtree(base, ignore_errors=True)
    os.makedirs(base, exist_ok=True)
    habitat = Habitat(os.path.join(base, "habitat"), "habitat-emergente")
    plan = Planificador(habitat)

    extractora = habitat.crear_colonia("extractora", ["extraccion"])
    formateadora = habitat.crear_colonia("formateadora", ["formateo"])
    descubridora = habitat.crear_colonia("descubridora", ["descubrimiento", "composicion"])
    clasificadora = habitat.crear_colonia("clasificadora", ["clasificacion"])
    consumidora = habitat.crear_colonia("consumidora", ["uso"])

    plan.encolar("programar_extraccion", extractora["id"])
    plan.encolar("programar_formateo", formateadora["id"])
    plan.encolar("programar_clasificacion", clasificadora["id"])
    plan.procesar()

    # la descubridora no posee ninguna capacidad: debe encontrarlas en el entorno
    propias_antes = habitat.capacidades_de(descubridora["id"])
    herramientas = _registro(habitat)
    for herramienta in herramientas:
        habitat.tablero.publicar("oferta_capacidad", {
            "herramienta": herramienta.id, "tipo": herramienta.tipo,
            "contrato": herramienta.contrato, "colonia": herramienta.procedencia.get("colonia")})

    pares = programador.descubrir_pares(herramientas)
    elegido = pares[0] if pares else None
    por_id = {h.id: h for h in herramientas}
    sintetizada = None
    verificacion = {"ok": False, "resultados": []}
    if elegido:
        sintetizada = programador.sintetizar_pipeline(descubridora["id"],
                                                      por_id[elegido["a"]],
                                                      por_id[elegido["b"]])
        verificacion = programador.verificar_pipeline(sintetizada, por_id[elegido["a"]],
                                                      por_id[elegido["b"]])
        habitat.registrar_herramienta(sintetizada, descubridora["id"])
        habitat.tablero.publicar("composicion_emergente", {
            "herramienta": sintetizada.id, "dependencias": sintetizada.dependencias,
            "descubierta_por": descubridora["id"], "sintesis": "contratos"})

    transferencia = None
    usos = []
    if sintetizada:
        transferencia = habitat.transferir(descubridora["id"], consumidora["id"],
                                           sintetizada.id)
        for documento in DOCUMENTOS:
            mision = plan.encolar("usar", consumidora["id"],
                                  {"herramienta": sintetizada.id,
                                   "entrada": {"texto": documento["texto"]}})
            plan.procesar()
            resultado = None
            for m in plan._misiones["misiones"]:  # noqa: SLF001 - evidencia
                if m["id"] == mision["id"]:
                    resultado = m.get("resultado") or {}
            salida = resultado.get("salida") if isinstance(resultado, dict) else {}
            ficha = ((salida or {}).get("paso_b") or {}).get("ficha") or ""
            usos.append({"texto": documento["texto"], "pedido_esperado": documento["pedido"],
                         "ficha": ficha, "aciertos": int(documento["pedido"] in ficha)})

    # rechazo explícito de un par incompatible
    rechazo = None
    clasificador = next((h for h in herramientas if h.tipo == "clasificacion"), None)
    formateador = next((h for h in herramientas if h.tipo == "formateo"), None)
    if clasificador and formateador:
        rechazo = programador.compatibilidad(clasificador, formateador)

    estado = habitat.estado()
    checkpoint = habitat.ciclo(lambda h: {"herramientas": len(h.estado()["herramientas"])})
    estado = habitat.estado()
    recuperado = Habitat(os.path.join(base, "habitat"), "habitat-emergente")

    condiciones = {
        "1_descubre_sin_poseer": len(propias_antes) == 0 and len(herramientas) >= 2,
        "2_pares_por_contrato": len(pares) >= 1,
        "3_par_con_datos_compartidos": bool(elegido and elegido["campos_compartidos"]),
        "4_rechaza_incompatible": bool(rechazo and not rechazo["compatible"]),
        "5_sintesis_desde_contratos": bool(
            sintetizada and sintetizada.procedencia.get("sintesis") == "contratos"),
        "6_pruebas_generadas": bool(verificacion["resultados"]),
        "7_verificada": bool(verificacion["ok"]),
        "8_nueva_y_con_dependencias": bool(
            sintetizada and set(sintetizada.dependencias) == set(
                (elegido["a"], elegido["b"]) if elegido else [])),
        "9_transferida_y_ejecutada": bool(
            transferencia and transferencia.get("ok")
            and transferencia.get("ejecutada_en_destino")),
        "10_uso_en_no_vistos": all(u["aciertos"] for u in usos) and len(usos) == len(DOCUMENTOS),
        "11_sin_api_comercial": all(
            (h.procedencia or {}).get("consultas_externas") == 0
            for h in _registro(recuperado)),
        "12_persistencia": len(_registro(recuperado)) == len(_registro(habitat)),
    }
    cumple = sum(1 for v in condiciones.values() if v)
    registro = {
        "id": "EXP-EMERGENTE-%s" % marca,
        "fecha": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "hipotesis": ("Una colonia sin capacidades propias descubre en el entorno dos "
                      "artefactos compatibles, sintetiza un pipeline nuevo a partir de sus "
                      "contratos y lo transmite ejecutable a otra colonia."),
        "diseno": {"colonias": [extractora["nombre"], formateadora["nombre"],
                                clasificadora["nombre"], descubridora["nombre"],
                                consumidora["nombre"]],
                   "descubrimiento": "contratos de los manifiestos",
                   "sintesis": "generica (asignaciones derivadas campo a campo)",
                   "documentos_no_vistos": len(DOCUMENTOS),
                   "checkpoint": checkpoint},
        "condiciones": condiciones,
        "cumplidas": cumple,
        "total": len(condiciones),
        "pares_descubiertos": pares,
        "par_elegido": elegido,
        "pipeline": {"id": sintetizada.id if sintetizada else None,
                     "hash": sintetizada.hash if sintetizada else None,
                     "dependencias": sintetizada.dependencias if sintetizada else None},
        "verificacion": verificacion,
        "rechazo_incompatible": rechazo,
        "transferencia": transferencia,
        "usos_no_vistos": usos,
        "evidencia": {"tablero": "habitat/tablero.json",
                      "eventos": "habitat/eventos.jsonl"},
        "veredicto": ("composicion_emergente_funcional" if cumple >= 11 else
                      "composicion_emergente_parcial" if cumple >= 8 else "no_demostrada"),
    }
    with open(os.path.join(base, "resultado.json"), "w", encoding="utf-8") as handle:
        json.dump(registro, handle, indent=2, ensure_ascii=False)
    print("emergente: %d/%d condiciones · %s · pares=%d · pipeline=%s" % (
        cumple, len(condiciones), registro["veredicto"], len(pares),
        sintetizada.id if sintetizada else None), flush=True)
    for nombre, valor in condiciones.items():
        print("  %-32s %s" % (nombre, valor), flush=True)
    print("evidencia: %s" % base, flush=True)
    return registro


def main(argv=None):
    ejecutar()
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
