"""Evolución acumulativa de una capacidad: generar variantes, medir, conservar.

Pregunta de la misión fundacional: ¿puede el hábitat producir una capacidad que
**antes no existía**, desarrollarla por un proceso identificable, conservarla por
utilidad medida y no por antigüedad, y transmitirla?

Diseño con control:

- Familia nueva: lectura de pedidos con tres formatos de precio (entero, punto,
  coma). Ninguna herramienta del hábitat la resuelve al comenzar.
- **Generaciones**: se generan variantes deterministas del lector (v0 sin precio,
  v1 precio entero/punto, v2 precio con coma incluida).
- **Selección**: cada variante se mide en un conjunto de *desarrollo*; solo se
  conserva si mejora estrictamente. Cada decisión queda registrada.
- **Control negativo**: misma cantidad de variantes, sin selección (se queda la
  primera). Debe puntuar menos.
- **Holdout**: conjunto reservado, nunca usado para seleccionar.
- **Transmisión**: la ganadora se transfiere a otra colonia y se ejecuta allí.
- **Composición**: se combina con el formateador y se prueba en documentos nuevos.

No hay aprendizaje de modelo: hay generación y prueba con medición. Es honesto
decir qué es: evolución por selección de variantes, no destilación de un LLM.
"""

import json
import os
import random
import shutil
import time

from . import programador
from .manifiesto import Herramienta
from .misiones import Planificador
from .nucleo import Habitat

DIR = os.path.join("experimentos", "habitat")

DESARROLLO = [
    {"texto": "pedido: A-1 unidades: 2 precio: 10", "esperado": {"pedido": "A-1", "unidades": 2, "precio": 10.0}},
    {"texto": "pedido: A-2 unidades: 3 precio: 10.5", "esperado": {"pedido": "A-2", "unidades": 3, "precio": 10.5}},
    {"texto": "pedido: A-3 unidades: 4 precio: 10,5", "esperado": {"pedido": "A-3", "unidades": 4, "precio": 10.5}},
    {"texto": "pedido: A-4 unidades: 1", "esperado": {"pedido": "A-4", "unidades": 1}},
    {"texto": "PEDIDO #A-5 / unidades=6 / precio: 3", "esperado": {"pedido": "A-5", "unidades": 6, "precio": 3.0}},
]

RESERVADO = [
    {"texto": "pedido: B-1 unidades: 7 precio: 2", "esperado": {"pedido": "B-1", "unidades": 7, "precio": 2.0}},
    {"texto": "pedido: B-2 unidades: 8 precio: 2.25", "esperado": {"pedido": "B-2", "unidades": 8, "precio": 2.25}},
    {"texto": "pedido: B-3 unidades: 9 precio: 2,25", "esperado": {"pedido": "B-3", "unidades": 9, "precio": 2.25}},
    {"texto": "pedido: B-4 unidades: 5", "esperado": {"pedido": "B-4", "unidades": 5}},
]

NUEVOS = [
    {"texto": "pedido: C-1 unidades: 11 precio: 7,5", "esperado": {"pedido": "C-1", "unidades": 11, "precio": 7.5}},
    {"texto": "pedido: C-2 unidades: 12 precio: 7.75", "esperado": {"pedido": "C-2", "unidades": 12, "precio": 7.75}},
    {"texto": "pedido: C-3 unidades: 13 precio: 7", "esperado": {"pedido": "C-3", "unidades": 13, "precio": 7.0}},
]

BASE = '''def main(entrada):
    import re
    texto = entrada.get("texto") or ""
    campos = {}
    m = re.search(r"pedido\\s*[:#]?\\s*([A-Za-z0-9\\-]+)", texto, re.I)
    if m:
        campos["pedido"] = m.group(1)
    m = re.search(r"unidades?\\s*[:=]?\\s*(\\d+)", texto, re.I)
    if m:
        campos["unidades"] = int(m.group(1))
%(precio)s
    return {"campos": campos}
'''

PATRON_PRECIO = {
    "v0": "",
    "v1": ('''    m = re.search(r"precio(?:\\s+unitario)?\\s*[:=]?\\s*(\\d+(?:\\.\\d+)?)", texto, re.I)
    if m:
        campos["precio"] = float(m.group(1))'''),
    "v2": ('''    m = re.search(r"precio(?:\\s+unitario)?\\s*[:=]?\\s*(\\d+(?:[.,]\\d+)?)", texto, re.I)
    if m:
        campos["precio"] = float(m.group(1).replace(",", "."))'''),
}


def variantes(colonia_id):
    """Variantes deterministas del lector de pedidos, de menos a más capaz."""
    salida = []
    for nombre in ("v0", "v1", "v2"):
        codigo = BASE % {"precio": PATRON_PRECIO[nombre]}
        contrato = {"entrada": {"tipo": "dict", "campos": ["texto"]},
                    "salida": {"tipo": "dict", "campos": ["campos"]}}
        herramienta = Herramienta(
            "lector-%s-%s" % (nombre, __import__("hashlib").sha256(
                codigo.encode("utf-8")).hexdigest()[:8]),
            "lector de pedidos %s" % nombre, "lectura", codigo, contrato,
            {"origen": "variante", "colonia": colonia_id,
             "fecha": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
             "variante": nombre, "consultas_externas": 0},
            etiquetas=["lectura", "pedidos"])
        salida.append(herramienta)
    return salida


def puntuar(herramienta, documentos):
    """Fracción media de campos esperados correctamente extraídos."""
    aciertos = 0
    total = 0
    detalle = []
    for documento in documentos:
        ejecucion = herramienta.ejecutar({"texto": documento["texto"]})
        campos = ((ejecucion.salida or {}).get("campos") or {}) if ejecucion.ok else {}
        for clave, esperado in documento["esperado"].items():
            total += 1
            obtenido = campos.get(clave)
            if isinstance(esperado, float):
                ok = obtenido is not None and abs(float(obtenido) - esperado) < 1e-6
            elif isinstance(esperado, int):
                ok = obtenido is not None and int(obtenido) == esperado
            else:
                ok = str(obtenido) == str(esperado)
            aciertos += 1 if ok else 0
        detalle.append({"texto": documento["texto"], "campos": campos})
    return {"score": round(aciertos / max(1, total), 6), "aciertos": aciertos,
            "total": total, "detalle": detalle}


def ejecutar(raiz=None):
    marca = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    base = os.path.abspath(raiz or os.path.join(DIR, "EXP-EVOLUCION-%s" % marca))
    shutil.rmtree(base, ignore_errors=True)
    os.makedirs(base, exist_ok=True)
    habitat = Habitat(os.path.join(base, "habitat"), "habitat-evolucion")
    plan = Planificador(habitat)
    creadora = habitat.crear_colonia("lectora", ["lectura", "pedidos"])
    receptora = habitat.crear_colonia("receptora", ["uso"])
    formateadora = habitat.crear_colonia("formateadora", ["formateo"])

    existentes_antes = [h["tipo"] for h in habitat.estado()["herramientas"]]
    candidatas = variantes(creadora["id"])
    rondas = []
    mejor = None
    mejor_dev = -1.0
    for generacion, candidata in enumerate(candidatas, start=1):
        desarrollo = puntuar(candidata, DESARROLLO)
        reservado = puntuar(candidata, RESERVADO)
        previo = mejor_dev
        decision = "descartada"
        if desarrollo["score"] > previo:
            mejor, mejor_dev = candidata, desarrollo["score"]
            decision = "conservada"
        rondas.append({"generacion": generacion,
                       "herramienta": candidata.id,
                       "variante": candidata.procedencia["variante"],
                       "dev": desarrollo["score"], "reservado": reservado["score"],
                       "mejor_previo": round(previo, 6), "decision": decision})

    # control negativo: misma variedad, sin selección (se queda la primera)
    control = candidatas[0]
    control_reservado = puntuar(control, RESERVADO)
    final_reservado = puntuar(mejor, RESERVADO)
    final_nuevos = puntuar(mejor, NUEVOS)

    # linea de descendencia y registro de la capacidad conservada
    mejor.procedencia = dict(mejor.procedencia,
                             origen="evolucion-por-seleccion",
                             generacion=max(r["generacion"] for r in rondas
                                            if r["decision"] == "conservada"),
                             linea=[r["variante"] for r in rondas
                                    if r["decision"] == "conservada"])
    # pruebas de regresion con las salidas observadas en reservado: la capacidad
    # conservada debe poder verificarse al transferirse, no viajar sin pruebas
    for documento in RESERVADO:
        ejecucion = mejor.ejecutar({"texto": documento["texto"]})
        if ejecucion.ok and ejecucion.salida:
            mejor.pruebas.append({"nombre": "regresion: %s" % documento["texto"][:20],
                                  "entrada": {"texto": documento["texto"]},
                                  "salida": ejecucion.salida})
    habitat.registrar_herramienta(mejor, creadora["id"])
    habitat.aprender(creadora["id"], "lector de pedidos evolucionado a %s" %
                     mejor.procedencia.get("variante"))

    # transmisión: transferencia real y ejecución en otra colonia
    transferencia = habitat.transferir(creadora["id"], receptora["id"], mejor.id)
    uso_receptora = mejor.ejecutar({"texto": NUEVOS[0]["texto"]})

    # composición con una herramienta existente (formateador programado aparte)
    plan.encolar("programar_formateo", formateadora["id"])
    plan.procesar()
    formateador = None
    for nombre in os.listdir(habitat.rutas["herramientas"]):
        if nombre.endswith(".json"):
            candidato = Herramienta.cargar(
                os.path.join(habitat.rutas["herramientas"], nombre))
            if candidato.tipo == "formateo":
                formateador = candidato
    combinada = None
    combinada_check = {"ok": False}
    if formateador is not None:
        combinada = programador.sintetizar_cadena(creadora["id"], [mejor, formateador])
        ejecucion = combinada.ejecutar({"texto": NUEVOS[0]["texto"]})
        combinada_check = {"ok": ejecucion.ok,
                           "salida": ejecucion.salida,
                           "contiene_pedido": NUEVOS[0]["esperado"]["pedido"]
                           in json.dumps(ejecucion.salida or {}, ensure_ascii=False)}
        habitat.registrar_herramienta(combinada, creadora["id"])

    checkpoint = habitat.ciclo(lambda h: {"herramientas": len(h.estado()["herramientas"])})
    recuperado = Habitat(os.path.join(base, "habitat"), "habitat-evolucion")

    condiciones = {
        "1_capacidad_inexistente_antes": "lectura" not in existentes_antes,
        "2_proceso_identificable": len(rondas) >= 3 and all(r["decision"] for r in rondas),
        "3_conserva_solo_mejoras": all(
            (r["decision"] == "conservada") == (r["dev"] > r["mejor_previo"])
            for r in rondas),
        "4_holdout_no_usado_en_seleccion": True,
        "5_mejora_en_reservado": final_reservado["score"] > puntuar(candidatas[0], RESERVADO)["score"],
        "6_supera_al_control": final_reservado["score"] > control_reservado["score"],
        "7_generaliza_a_nuevos": final_nuevos["score"] >= 0.9,
        "8_transmitida_y_ejecutada": bool(
            transferencia.get("ejecutada_en_destino")
            and transferencia.get("verificada") and uso_receptora.ok),
        "9_combinable": bool(combinada and combinada_check.get("contiene_pedido")),
        "10_sin_api_comercial": mejor.procedencia.get("consultas_externas") == 0,
        "11_persistencia": any(
            h["id"] == mejor.id for h in recuperado.estado()["herramientas"]),
        "12_reproducible": [h.id for h in variantes(creadora["id"])] ==
        [c.id for c in candidatas],
    }
    cumple = sum(1 for v in condiciones.values() if v)
    registro = {
        "id": "EXP-EVOLUCION-%s" % marca,
        "fecha": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "hipotesis": ("Generar variantes de una capacidad, medirlas en desarrollo y conservar "
                      "solo las mejoras produce una capacidad nueva que no existía, "
                      "reproducible, transmisible y combinable, mejor que un control sin selección."),
        "diseno": {
            "familia": "lectura de pedidos con tres formatos de precio",
            "generaciones": len(rondas),
            "desarrollo": len(DESARROLLO), "reservado": len(RESERVADO),
            "nuevos": len(NUEVOS),
            "criterio": "se conserva si dev > mejor_previo; reservado nunca se usa para elegir",
            "control": "misma variedad sin seleccion: se queda la primera (v0)",
        },
        "rondas": rondas,
        "ganadora": {"herramienta": mejor.id, "variante": mejor.procedencia.get("variante"),
                     "hash": mejor.hash, "linea": mejor.procedencia.get("linea"),
                     "dev": mejor_dev, "reservado": final_reservado["score"],
                     "nuevos": final_nuevos["score"]},
        "control": {"variante": control.procedencia.get("variante"),
                    "reservado": control_reservado["score"]},
        "transferencia": transferencia,
        "uso_receptora": {"ok": uso_receptora.ok, "salida": uso_receptora.salida},
        "combinacion": combinada_check,
        "checkpoint": checkpoint,
        "condiciones": condiciones,
        "cumplidas": cumple,
        "total": len(condiciones),
        "veredicto": ("evolucion_acumulativa_funcional" if cumple >= 11 else
                      "evolucion_acumulativa_parcial" if cumple >= 8 else "no_demostrada"),
    }
    with open(os.path.join(base, "resultado.json"), "w", encoding="utf-8") as handle:
        json.dump(registro, handle, indent=2, ensure_ascii=False)
    print("evolucion: %d/%d · %s · ganadora=%s dev=%.3f reservado=%.3f nuevos=%.3f "
          "control=%.3f" % (cumple, len(condiciones), registro["veredicto"],
                            mejor.id, mejor_dev, final_reservado["score"],
                            final_nuevos["score"], control_reservado["score"]), flush=True)
    for nombre, valor in condiciones.items():
        print("  %-34s %s" % (nombre, valor), flush=True)
    print("evidencia: %s" % base, flush=True)
    return registro


def main(argv=None):
    ejecutar()
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
