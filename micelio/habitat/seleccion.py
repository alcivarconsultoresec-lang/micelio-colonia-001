"""Experimento: selección de pipelines por UTILIDAD medida.

Diferencia con la composición emergente: aquí no basta ser compatible. La colonia
genera **varios candidatos** desde los contratos, los mide en un conjunto reservado
de documentos y conserva el mejor; los demás se descartan **con su razón registrada**.

Criterio pre-registrado: puntuación media en reservado; empate -> menos pasos;
empate -> orden estable por identificadores.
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

RESERVADOS = [
    ({"texto": "pedido: R-1 unidades: 4", "esperado": {"pedido": "R-1", "unidades": "4"}}),
    ({"texto": "pedido: R-2 precio: 7,5", "esperado": {"pedido": "R-2", "precio": "7.5"}}),
    ({"texto": "pedido: R-3", "esperado": {"pedido": "R-3"}}),
]
NO_VISTOS = [
    ("pedido: V-1 unidades: 9", "V-1"),
    ("pedido: V-2 unidades: 1 precio: 2,25", "V-2"),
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
    base = os.path.abspath(raiz or os.path.join(DIR, "EXP-SELECCION-%s" % marca))
    shutil.rmtree(base, ignore_errors=True)
    os.makedirs(base, exist_ok=True)
    habitat = Habitat(os.path.join(base, "habitat"), "habitat-seleccion")
    plan = Planificador(habitat)

    colonias = {nombre: habitat.crear_colonia(nombre, [nombre]) for nombre in
                ("extractora", "clasificadora", "formateadora", "archivadora",
                 "etiquetadora")}
    descubridora = habitat.crear_colonia("descubridora", ["descubrimiento"])
    consumidora = habitat.crear_colonia("consumidora", ["uso"])

    plan.encolar("programar_extraccion", colonias["extractora"]["id"])
    plan.encolar("programar_clasificacion", colonias["clasificadora"]["id"])
    plan.encolar("programar_formateo", colonias["formateadora"]["id"])
    plan.encolar("programar_archivo", colonias["archivadora"]["id"])
    plan.encolar("programar_etiquetado", colonias["etiquetadora"]["id"])
    plan.procesar()

    propias_antes = habitat.capacidades_de(descubridora["id"])
    herramientas = _registro(habitat)
    for herramienta in herramientas:
        habitat.tablero.publicar("oferta_capacidad",
                                 {"herramienta": herramienta.id,
                                  "contrato": herramienta.contrato})

    caminos = programador.descubrir_caminos(herramientas)
    candidatos = []
    for camino in caminos:
        try:
            cadena = programador.sintetizar_cadena(descubridora["id"], camino)
        except ValueError as error:
            candidatos.append({"pasos": [h.id for h in camino], "error": str(error)})
            continue
        puntajes = []
        for documento in RESERVADOS:
            entrada = {"texto": documento["texto"]}
            ejecucion = cadena.ejecutar(entrada)
            puntajes.append(programador.puntuar_salida(
                ejecucion.salida or {}, documento["esperado"]) if ejecucion.ok else 0.0)
        candidatos.append({
            "herramienta": cadena, "pasos": [h.id for h in camino],
            "tipos": [h.tipo for h in camino], "pasos_n": len(camino),
            "puntajes": puntajes,
            "puntuacion": round(sum(puntajes) / max(1, len(puntajes)), 6),
        })

    evaluados = [c for c in candidatos if "herramienta" in c]
    mejor = max(evaluados, key=lambda c: (c["puntuacion"], -c["pasos_n"], c["pasos"]))
    # seleccion: solo el mejor; el resto se descarta con razon explicita
    descartados = []
    for candidato in evaluados:
        if candidato is mejor:
            continue
        if candidato["puntuacion"] < mejor["puntuacion"]:
            razon = "puntuacion menor (%.3f < %.3f)" % (candidato["puntuacion"],
                                                       mejor["puntuacion"])
        elif candidato["pasos_n"] > mejor["pasos_n"]:
            razon = "empate con mas pasos (%d > %d)" % (candidato["pasos_n"],
                                                       mejor["pasos_n"])
        else:
            razon = "empate con orden posterior"
        descartados.append({"pasos": candidato["pasos"], "tipos": candidato["tipos"],
                            "puntuacion": candidato["puntuacion"], "razon": razon})

    ganadora = mejor["herramienta"]
    registradas_antes = len(_registro(habitat))
    # pruebas de regresion del ganador con las salidas observadas en reservado:
    # el artefacto debe poder verificarse al transferirse, no viajar sin pruebas
    for documento in RESERVADOS:
        ejecucion = ganadora.ejecutar({"texto": documento["texto"]})
        if ejecucion.ok and ejecucion.salida:
            ganadora.pruebas.append({"nombre": "regresion reservado: %s" % documento["texto"][:24],
                                     "entrada": {"texto": documento["texto"]},
                                     "salida": ejecucion.salida})
    verificacion = ganadora.verificar()
    habitat.registrar_herramienta(ganadora, descubridora["id"])
    habitat.tablero.publicar("pipeline_seleccionado",
                             {"herramienta": ganadora.id, "pasos": ganadora.dependencias,
                              "puntuacion": mejor["puntuacion"],
                              "descartados": len(descartados)})

    transferencia = habitat.transferir(descubridora["id"], consumidora["id"], ganadora.id)
    usos = []
    for texto, esperado in NO_VISTOS:
        mision = plan.encolar("usar", consumidora["id"],
                              {"herramienta": ganadora.id, "entrada": {"texto": texto}})
        plan.procesar()
        resultado = {}
        for m in plan._misiones["misiones"]:  # noqa: SLF001 - evidencia
            if m["id"] == mision["id"]:
                resultado = m.get("resultado") or {}
        salida = resultado.get("salida") if isinstance(resultado, dict) else {}
        usos.append({"texto": texto, "esperado": esperado,
                     "aciertos": int(esperado in json.dumps(salida or {},
                                                            ensure_ascii=False))})

    checkpoint = habitat.ciclo(lambda h: {"herramientas": len(h.estado()["herramientas"])})
    recuperado = Habitat(os.path.join(base, "habitat"), "habitat-seleccion")

    condiciones = {
        "1_descubre_sin_poseer": len(propias_antes) == 0 and len(herramientas) == 5,
        "2_candidatos_multiples": len(evaluados) >= 4,
        "3_medido_en_reservado": all(len(c["puntajes"]) == len(RESERVADOS)
                                     for c in evaluados),
        "4_mejor_por_puntuacion": mejor["puntuacion"] == max(
            c["puntuacion"] for c in evaluados),
        "5_desempate_por_simplicidad": (
            mejor["pasos_n"] <= min(c["pasos_n"] for c in evaluados
                                    if c["puntuacion"] == mejor["puntuacion"])),
        "6_descartados_con_razon": len(descartados) == len(evaluados) - 1
        and all(d["razon"] for d in descartados),
        "7_registra_solo_ganador": len(_registro(habitat)) == registradas_antes + 1,
        "8_ganadora_con_dependencias": ganadora.dependencias == mejor["pasos"],
        "9_transferida_y_verificada": bool(
            transferencia and transferencia.get("ok")
            and transferencia.get("ejecutada_en_destino")
            and transferencia.get("verificada")),
        "10_uso_en_no_vistos": all(u["aciertos"] for u in usos) and len(usos) == len(NO_VISTOS),
        "11_sin_api_comercial": all(
            (h.procedencia or {}).get("consultas_externas") == 0
            for h in _registro(recuperado)),
        "12_persistencia": len(_registro(recuperado)) == len(_registro(habitat)),
    }
    cumple = sum(1 for v in condiciones.values() if v)
    registro = {
        "id": "EXP-SELECCION-%s" % marca,
        "fecha": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "hipotesis": ("Una colonia que descubre varios pipelines compatibles elige el de "
                      "mayor utilidad medida en datos reservados y descarta el resto con razon."),
        "diseno": {
            "criterio_pre_registrado": "puntuacion media en reservado; empate -> menos pasos",
            "reservados": [d["texto"] for d in RESERVADOS],
            "no_vistos": [t for t, _ in NO_VISTOS],
            "colonias": [c["nombre"] for c in habitat.colonias()],
        },
        "candidatos": [{"pasos": c["pasos"], "tipos": c["tipos"],
                        "puntuacion": c["puntuacion"], "puntajes": c["puntajes"]}
                       for c in evaluados],
        "ganador": {"herramienta": ganadora.id, "pasos": mejor["pasos"],
                    "tipos": mejor["tipos"], "puntuacion": mejor["puntuacion"],
                    "hash": ganadora.hash, "dependencias": ganadora.dependencias},
        "descartados": descartados,
        "verificacion": verificacion,
        "transferencia": transferencia,
        "usos_no_vistos": usos,
        "condiciones": condiciones,
        "cumplidas": cumple,
        "total": len(condiciones),
        "veredicto": ("seleccion_por_utilidad_funcional" if cumple >= 11 else
                      "seleccion_por_utilidad_parcial" if cumple >= 8 else "no_demostrada"),
    }
    with open(os.path.join(base, "resultado.json"), "w", encoding="utf-8") as handle:
        json.dump(registro, handle, indent=2, ensure_ascii=False)
    print("seleccion: %d/%d · %s · candidatos=%d · ganador=%s (%s, %.3f)" % (
        cumple, len(condiciones), registro["veredicto"], len(evaluados),
        ganadora.id, "->".join(mejor["tipos"]), mejor["puntuacion"]), flush=True)
    for nombre, valor in condiciones.items():
        print("  %-34s %s" % (nombre, valor), flush=True)
    print("evidencia: %s" % base, flush=True)
    return registro


def main(argv=None):
    ejecutar()
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
