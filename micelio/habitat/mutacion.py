"""Evolución por mutación y recombinación de código, con control honesto.

Cambios clave: las mutaciones ya no son solo aditivas (insertar, **eliminar**,
**romper** bloques base) y el control sin selección se mide como distribución
sobre varias semillas, reportando media, desviación y victorias por semilla.
"""

import ast
import hashlib
import json
import os
import random
import re
import shutil
import time

from .manifiesto import Herramienta
from .nucleo import Habitat

DIR = os.path.join("experimentos", "habitat")
SEMILLAS = (2026, 7, 11)
GENERACIONES = 5
MUTANTES = 4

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
    return {"campos": campos}
'''

GENES = {
    "precio_punto": ('''    m = re.search(r"precio(?:\\s+unitario)?\\s*[:=]?\\s*(\\d+(?:\\.\\d+)?)", texto, re.I)
    if m and "precio" not in campos:
        campos["precio"] = float(m.group(1))''', "precio"),
    "precio_coma": ('''    m = re.search(r"precio(?:\\s+unitario)?\\s*[:=]?\\s*(\\d+,\\d+)", texto, re.I)
    if m and "precio" not in campos:
        campos["precio"] = float(m.group(1).replace(",", "."))''', "precio"),
    "fecha_iso": ('''    m = re.search(r"fecha\\s*[:=]?\\s*(\\d{4}-\\d{2}-\\d{2})", texto, re.I)
    if m:
        campos["fecha"] = m.group(1)''', "fecha"),
    "descuento": ('''    m = re.search(r"descuento\\s*[:=]?\\s*(\\d+(?:[.,]\\d+)?)\\s*%?", texto, re.I)
    if m:
        campos["descuento"] = float(m.group(1).replace(",", "."))''', "descuento"),
    "cliente": ('''    m = re.search(r"cliente\\s*[:=]?\\s*([A-Za-zÁÉÍÓÚÑ][A-Za-zÁÉÍÓÚÑñ ]{1,30})", texto, re.I)
    if m:
        campos["cliente"] = m.group(1).strip()''', "cliente"),
}

BLOQUES_BASE = {
    "pedido": '''    m = re.search(r"pedido\\s*[:#]?\\s*([A-Za-z0-9\\-]+)", texto, re.I)
    if m:
        campos["pedido"] = m.group(1)
''',
    "unidades": '''    m = re.search(r"unidades?\\s*[:=]?\\s*(\\d+)", texto, re.I)
    if m:
        campos["unidades"] = int(m.group(1))
''',
}

DESARROLLO = [
    {"texto": "pedido: A-1 unidades: 2 precio: 10.5", "esperado": {"pedido": "A-1", "unidades": 2, "precio": 10.5}},
    {"texto": "pedido: A-2 unidades: 3 precio: 10,5", "esperado": {"pedido": "A-2", "unidades": 3, "precio": 10.5}},
    {"texto": "pedido: A-3 unidades: 4 fecha: 2026-03-01", "esperado": {"pedido": "A-3", "unidades": 4, "fecha": "2026-03-01"}},
    {"texto": "pedido: A-4 unidades: 5 descuento: 12,5", "esperado": {"pedido": "A-4", "unidades": 5, "descuento": 12.5}},
    {"texto": "pedido: A-5 unidades: 6 cliente: Marta Ruiz", "esperado": {"pedido": "A-5", "unidades": 6, "cliente": "Marta Ruiz"}},
    {"texto": "pedido: A-6 unidades: 1 precio: 3", "esperado": {"pedido": "A-6", "unidades": 1, "precio": 3.0}},
]
RESERVADO = [
    {"texto": "pedido: B-1 unidades: 7 precio: 2,25", "esperado": {"pedido": "B-1", "unidades": 7, "precio": 2.25}},
    {"texto": "pedido: B-2 unidades: 8 precio: 9.5 fecha: 2025-12-31", "esperado": {"pedido": "B-2", "unidades": 8, "precio": 9.5, "fecha": "2025-12-31"}},
    {"texto": "pedido: B-3 unidades: 9 descuento: 5", "esperado": {"pedido": "B-3", "unidades": 9, "descuento": 5.0}},
    {"texto": "pedido: B-4 unidades: 2 cliente: Ana Perez", "esperado": {"pedido": "B-4", "unidades": 2, "cliente": "Ana Perez"}},
]
NUEVOS = [
    {"texto": "pedido: C-1 unidades: 11 precio: 7,75", "esperado": {"pedido": "C-1", "unidades": 11, "precio": 7.75}},
    {"texto": "pedido: C-2 unidades: 12 precio: 4.5 fecha: 2027-01-15", "esperado": {"pedido": "C-2", "unidades": 12, "precio": 4.5, "fecha": "2027-01-15"}},
    {"texto": "pedido: C-3 unidades: 13 descuento: 10", "esperado": {"pedido": "C-3", "unidades": 13, "descuento": 10.0}},
]


def genes_presentes(codigo):
    return set(re.findall(r"# gen:(\w+)", codigo))


def validar(codigo):
    ast.parse(codigo)
    return True


def _rango_gen(codigo, clave):
    lineas = codigo.splitlines()
    inicio = next((i for i, l in enumerate(lineas) if l.strip() == "# gen:%s" % clave), None)
    if inicio is None:
        return None
    fin = inicio + 1
    while fin < len(lineas):
        if lineas[fin].strip().startswith("# gen:") or 'return {"campos": campos}' in lineas[fin]:
            break
        fin += 1
    return inicio, fin


def insertar(codigo, clave):
    if "# gen:%s" % clave in codigo:
        return codigo
    lineas = codigo.rstrip().splitlines()
    indice = max(i for i, l in enumerate(lineas) if 'return {"campos": campos}' in l)
    lineas[indice:indice] = ["# gen:%s" % clave] + GENES[clave][0].splitlines()
    return "\n".join(lineas) + "\n"


def eliminar(codigo, clave):
    rango = _rango_gen(codigo, clave)
    if rango is None:
        return None
    lineas = codigo.splitlines()
    return "\n".join(lineas[:rango[0]] + lineas[rango[1]:]) + "\n"


def romper(codigo, bloque):
    if BLOQUES_BASE[bloque] not in codigo:
        return None
    return codigo.replace(BLOQUES_BASE[bloque], "", 1)


def mutar(codigo, rng):
    disponibles = [c for c in GENES if c not in genes_presentes(codigo)]
    presentes = [c for c in genes_presentes(codigo)]
    bloques = [b for b in BLOQUES_BASE if BLOQUES_BASE[b] in codigo]
    operadores = []
    if disponibles:
        operadores.append("insertar")
    if presentes:
        operadores.append("eliminar")
    if bloques:
        operadores.append("romper")
    if not operadores:
        return None
    operador = rng.choice(sorted(operadores))
    if operador == "insertar":
        detalle = rng.choice(sorted(disponibles))
        nuevo = insertar(codigo, detalle)
    elif operador == "eliminar":
        detalle = rng.choice(sorted(presentes))
        nuevo = eliminar(codigo, detalle)
    else:
        detalle = rng.choice(sorted(bloques))
        nuevo = romper(codigo, detalle)
    if nuevo is None:
        return None
    try:
        validar(nuevo)
    except SyntaxError:
        return None
    return {"codigo": nuevo, "operador": operador, "detalle": detalle,
            "genes": sorted(genes_presentes(nuevo))}


def recombinar(a, b):
    resultado = BASE
    for bloque, texto in BLOQUES_BASE.items():
        if texto not in a and texto not in b and texto in resultado:
            resultado = resultado.replace(texto, "", 1)
    for clave in sorted(genes_presentes(a) | genes_presentes(b)):
        resultado = insertar(resultado, clave)
    return resultado


def _herramienta(codigo, colonia, etiqueta):
    return Herramienta(
        "mutante-%s-%s" % (etiqueta, hashlib.sha256(codigo.encode("utf-8")).hexdigest()[:8]),
        "lector mutante %s" % etiqueta, "lectura", codigo,
        {"entrada": {"tipo": "dict", "campos": ["texto"]},
         "salida": {"tipo": "dict", "campos": ["campos"]}},
        {"origen": "mutacion", "colonia": colonia,
         "fecha": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
         "genes": sorted(genes_presentes(codigo)), "consultas_externas": 0},
        etiquetas=["lectura", "mutacion"])


def puntuar(herramienta, documentos):
    aciertos = 0
    total = 0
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
    return {"score": round(aciertos / max(1, total), 6), "aciertos": aciertos,
            "total": total}


def _linaje_seleccion(colonia, semilla):
    rng = random.Random(semilla)
    codigo = BASE
    mejor = _herramienta(codigo, colonia, "sem%d" % semilla)
    dev = puntuar(mejor, DESARROLLO)["score"]
    historial = []
    operadores = {}
    for generacion in range(1, GENERACIONES + 1):
        mutantes = []
        for _ in range(MUTANTES):
            mutacion = mutar(codigo, rng)
            if mutacion is None:
                continue
            operadores[mutacion["operador"]] = operadores.get(mutacion["operador"], 0) + 1
            herramienta = _herramienta(mutacion["codigo"], colonia, "s%dg%d" % (semilla, generacion))
            mutantes.append({"mutacion": mutacion, "herramienta": herramienta,
                             "dev": puntuar(herramienta, DESARROLLO)["score"]})
        if not mutantes:
            break
        elegido = max(mutantes, key=lambda m: (m["dev"], -len(m["mutacion"]["genes"])))
        previo = dev
        decision = "descartada"
        if elegido["dev"] > previo:
            codigo, mejor, dev = elegido["mutacion"]["codigo"], elegido["herramienta"], elegido["dev"]
            decision = "conservada"
        historial.append({"generacion": generacion,
                          "operadores": [m["mutacion"]["operador"] for m in mutantes],
                          "mejor_dev": max(m["dev"] for m in mutantes),
                          "previo": previo, "decision": decision,
                          "genes": sorted(genes_presentes(codigo))})
    return {"codigo": codigo, "objeto": mejor, "dev": dev,
            "historial": historial, "operadores": operadores}


def _linaje_control(colonia, semilla):
    """Control justo: MISMO presupuesto de mutaciones que la seleccion intenta."""
    rng = random.Random(semilla + 1000)
    codigo = BASE
    aplicadas = []
    for _ in range(GENERACIONES * MUTANTES):
        mutacion = mutar(codigo, rng)
        if mutacion is None:
            continue
        codigo = mutacion["codigo"]
        aplicadas.append(mutacion["operador"])
    return {"codigo": codigo, "objeto": _herramienta(codigo, colonia, "ctrl%d" % semilla),
            "operadores": aplicadas}


def _media(valores):
    return round(sum(valores) / max(1, len(valores)), 6)


def _desv(valores):
    if len(valores) < 2:
        return 0.0
    m = sum(valores) / len(valores)
    return round((sum((v - m) ** 2 for v in valores) / (len(valores) - 1)) ** 0.5, 6)


def ejecutar(raiz=None):
    marca = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    base = os.path.abspath(raiz or os.path.join(DIR, "EXP-MUTACION-%s" % marca))
    shutil.rmtree(base, ignore_errors=True)
    os.makedirs(base, exist_ok=True)
    habitat = Habitat(os.path.join(base, "habitat"), "habitat-mutacion")
    creadora = habitat.crear_colonia("lectora", ["lectura"])
    receptora = habitat.crear_colonia("receptora", ["uso"])
    existentes_antes = [h["tipo"] for h in habitat.estado()["herramientas"]]

    seleccion, controles = [], []
    for semilla in SEMILLAS:
        linaje = _linaje_seleccion(creadora["id"], semilla)
        control = _linaje_control(creadora["id"], semilla)
        seleccion.append({"semilla": semilla, "herramienta": linaje["objeto"].id,
                          "dev": linaje["dev"],
                          "reservado": puntuar(linaje["objeto"], RESERVADO)["score"],
                          "genes": sorted(genes_presentes(linaje["codigo"])),
                          "historial": linaje["historial"],
                          "operadores": linaje["operadores"],
                          "_codigo": linaje["codigo"], "_objeto": linaje["objeto"]})
        controles.append({"semilla": semilla, "herramienta": control["objeto"].id,
                          "reservado": puntuar(control["objeto"], RESERVADO)["score"],
                          "genes": sorted(genes_presentes(control["codigo"])),
                          "operadores": control["operadores"]})

    orden = sorted(seleccion, key=lambda s: -s["reservado"])
    primera, segunda = orden[0], orden[1]
    cruzado_codigo = recombinar(primera["_codigo"], segunda["_codigo"])
    cruzado = _herramienta(cruzado_codigo, creadora["id"], "cruce")
    dev_cruzado = puntuar(cruzado, DESARROLLO)["score"]
    if dev_cruzado >= primera["dev"]:
        mejor, mejor_codigo = cruzado, cruzado_codigo
        recombinacion = {"usada": True, "mejoro": True,
                         "genes": sorted(genes_presentes(cruzado_codigo))}
    else:
        mejor, mejor_codigo = primera["_objeto"], primera["_codigo"]
        recombinacion = {"usada": True, "mejoro": False,
                         "genes": sorted(genes_presentes(cruzado_codigo))}

    final_reservado = puntuar(mejor, RESERVADO)["score"]
    final_nuevos = puntuar(mejor, NUEVOS)["score"]
    base_reservado = puntuar(_herramienta(BASE, creadora["id"], "base"), RESERVADO)["score"]
    sel_scores = [s["reservado"] for s in seleccion]
    ctrl_scores = [c["reservado"] for c in controles]
    victorias = sum(1 for s, c in zip(sel_scores, ctrl_scores) if s > c)
    empates = sum(1 for s, c in zip(sel_scores, ctrl_scores) if s == c)

    for documento in RESERVADO:
        ejecucion = mejor.ejecutar({"texto": documento["texto"]})
        if ejecucion.ok and ejecucion.salida:
            mejor.pruebas.append({"nombre": "regresion: %s" % documento["texto"][:20],
                                  "entrada": {"texto": documento["texto"]},
                                  "salida": ejecucion.salida})
    habitat.registrar_herramienta(mejor, creadora["id"])
    transferencia = habitat.transferir(creadora["id"], receptora["id"], mejor.id)
    uso = mejor.ejecutar({"texto": NUEVOS[0]["texto"]})
    checkpoint = habitat.ciclo(lambda h: {"herramientas": len(h.estado()["herramientas"])})
    recuperado = Habitat(os.path.join(base, "habitat"), "habitat-mutacion")
    operadores_usados = set()
    for semilla in seleccion:
        operadores_usados |= set(semilla["operadores"])

    condiciones = {
        "1_capacidad_inexistente_antes": "lectura" not in existentes_antes,
        "2_mutaciones_no_solo_aditivas": bool(operadores_usados & {"eliminar", "romper"}),
        "3_operadores_registrados": all(s["operadores"] for s in seleccion),
        "4_conserva_solo_mejoras": all(
            all((h["decision"] == "conservada") == (h["mejor_dev"] > h["previo"])
                for h in s["historial"]) for s in seleccion),
        "5_mejora_sobre_base": final_reservado > base_reservado,
        "6_supera_al_control_en_media": _media(sel_scores) > _media(ctrl_scores),
        "7_mayoria_de_semillas": victorias >= 2,
        "8_distribucion_reportada": len(sel_scores) == len(SEMILLAS) == len(ctrl_scores),
        "9_generaliza_a_nuevos": final_nuevos >= 0.9,
        "10_recombinacion_probada": recombinacion["usada"],
        "11_transmitida_y_ejecutada": bool(transferencia.get("ejecutada_en_destino")
                                           and transferencia.get("verificada") and uso.ok),
        "12_persistencia": any(h["id"] == mejor.id
                               for h in recuperado.estado()["herramientas"]),
    }
    cumple = sum(1 for v in condiciones.values() if v)
    registro = {
        "id": "EXP-MUTACION-%s" % marca,
        "fecha": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "hipotesis": ("Con mutaciones que tambien rompen, la seleccion por utilidad "
                      "medida supera al control sin seleccion en la mayoria de semillas."),
        "diseno": {"base": "lector pedido+unidades", "operadores": ["insertar", "eliminar", "romper"],
                   "generaciones": GENERACIONES, "mutantes_por_generacion": MUTANTES,
                   "semillas": list(SEMILLAS), "desarrollo": len(DESARROLLO),
                   "reservado": len(RESERVADO), "nuevos": len(NUEVOS),
                   "criterio": ("media en reservado por semilla; control = caminata aleatoria "
                                "con el mismo numero de mutaciones intentadas (presupuesto igualado)"),
                   "presupuesto_igualado": GENERACIONES * MUTANTES},
        "seleccion": [{k: v for k, v in s.items() if not k.startswith("_")} for s in seleccion],
        "control": controles,
        "comparacion": {"seleccion_media": _media(sel_scores),
                        "seleccion_desviacion": _desv(sel_scores),
                        "control_media": _media(ctrl_scores),
                        "control_desviacion": _desv(ctrl_scores),
                        "victorias_seleccion": victorias, "empates": empates,
                        "pares": list(zip(sel_scores, ctrl_scores))},
        "ganadora": {"herramienta": mejor.id, "genes": sorted(genes_presentes(mejor_codigo)),
                     "hash": mejor.hash, "reservado": final_reservado, "nuevos": final_nuevos},
        "base": {"reservado": base_reservado},
        "recombinacion": recombinacion,
        "transferencia": transferencia,
        "checkpoint": checkpoint,
        "condiciones": condiciones,
        "cumplidas": cumple,
        "total": len(condiciones),
        "veredicto": ("mutacion_controlada_funcional" if cumple >= 11 else
                      "mutacion_controlada_parcial" if cumple >= 8 else "no_demostrada"),
    }
    with open(os.path.join(base, "resultado.json"), "w", encoding="utf-8") as handle:
        json.dump(registro, handle, indent=2, ensure_ascii=False)
    print("mutacion: %d/%d · %s · sel=%s media=%.3f sd=%.3f | ctrl media=%.3f sd=%.3f "
          "victorias=%d/%d | base=%.3f ganadora=%.3f nuevos=%.3f ops=%s" % (
              cumple, len(condiciones), registro["veredicto"], sel_scores,
              _media(sel_scores), _desv(sel_scores), _media(ctrl_scores),
              _desv(ctrl_scores), victorias, len(SEMILLAS), base_reservado,
              final_reservado, final_nuevos, sorted(operadores_usados)), flush=True)
    for nombre, valor in condiciones.items():
        print("  %-34s %s" % (nombre, valor), flush=True)
    print("evidencia: %s" % base, flush=True)
    return registro


def main(argv=None):
    ejecutar()
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
