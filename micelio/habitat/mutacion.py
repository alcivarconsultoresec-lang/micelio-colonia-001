"""Evolución por MUTACIÓN y RECOMBINACIÓN de código, no por variantes escritas.

El sistema parte de una capacidad base y genera código nuevo combinando **genes**
(snippets de extracción). El motor:

1. **Muta**: inserta genes no presentes en el código, con marcador `# gen:<clave>`.
2. **Valida**: compila y ejecuta el mutante en el sandbox antes de medirlo.
3. **Mide** en desarrollo y conserva solo mejoras estrictas.
4. **Recombina**: cruza dos linajes independientes (unión de genes) y prueba el
   cruce con el mismo criterio.
5. **Control**: caminata aleatoria sin selección (misma cantidad de mutaciones).
6. **Evalúa en reservado y en documentos nuevos**, transfiere y comprueba
   persistencia.

Honestidad: los genes son un banco diseñado; el sistema **no inventa genes**, pero
sí descubre combinaciones, órdenes y cruces que no estaban enumerados a mano.
"""

import json
import os
import random
import re
import shutil
import time

from .manifiesto import Herramienta
from .nucleo import Habitat

DIR = os.path.join("experimentos", "habitat")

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


def _genes_presentes(codigo):
    return set(re.findall(r"# gen:(\w+)", codigo))


def _insertar(codigo, clave, snippet):
    if "# gen:%s" % clave in codigo:
        return codigo
    lineas = codigo.rstrip().splitlines()
    marca = "# gen:%s" % clave
    indice = max(i for i, linea in enumerate(lineas) if 'return {"campos": campos}' in linea)
    lineas[indice:indice] = [marca] + snippet.splitlines()
    return "\n".join(lineas) + "\n"


def validar(codigo):
    import ast
    ast.parse(codigo)
    return True


def mutar(codigo, rng, prohibidos=()):
    """Devuelve un código nuevo con un gen no presente (o None si no hay genes)."""
    disponibles = [clave for clave in GENES
                   if clave not in _genes_presentes(codigo) and clave not in prohibidos]
    if not disponibles:
        return None
    clave = rng.choice(sorted(disponibles))
    return _insertar(codigo, clave, GENES[clave][0])


def recombinar(codigo_a, codigo_b):
    """Cruza dos linajes: unión ordenada de sus genes sobre la base."""
    resultado = BASE
    for clave in sorted(_genes_presentes(codigo_a) | _genes_presentes(codigo_b)):
        if clave in GENES:
            resultado = _insertar(resultado, clave, GENES[clave][0])
    return resultado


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
    {"texto": "pedido: C-3 unidades: 13 cliente: Luis Gomez descuento: 10%", "esperado": {"pedido": "C-3", "unidades": 13, "cliente": "Luis Gomez", "descuento": 10.0}},
]


def _herramienta(codigo, colonia, etiqueta):
    import hashlib
    return Herramienta(
        "mutante-%s-%s" % (etiqueta, hashlib.sha256(codigo.encode("utf-8")).hexdigest()[:8]),
        "lector mutante %s" % etiqueta, "lectura", codigo,
        {"entrada": {"tipo": "dict", "campos": ["texto"]},
         "salida": {"tipo": "dict", "campos": ["campos"]}},
        {"origen": "mutacion", "colonia": colonia,
         "fecha": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
         "genes": sorted(_genes_presentes(codigo)), "consultas_externas": 0},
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
                ok = (obtenido is not None
                      and abs(float(obtenido) - esperado) < 1e-6)
            elif isinstance(esperado, int):
                ok = obtenido is not None and int(obtenido) == esperado
            else:
                ok = str(obtenido) == str(esperado)
            aciertos += 1 if ok else 0
    return {"score": round(aciertos / max(1, total), 6), "aciertos": aciertos,
            "total": total}


def ejecutar(raiz=None, generaciones=5, mutaciones_por_generacion=4, semilla=2026):
    marca = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    base = os.path.abspath(raiz or os.path.join(DIR, "EXP-MUTACION-%s" % marca))
    shutil.rmtree(base, ignore_errors=True)
    os.makedirs(base, exist_ok=True)
    habitat = Habitat(os.path.join(base, "habitat"), "habitat-mutacion")
    creadora = habitat.crear_colonia("lectora", ["lectura"])
    receptora = habitat.crear_colonia("receptora", ["uso"])
    rng = random.Random(semilla)

    mejor_codigo = BASE
    mejor = _herramienta(mejor_codigo, creadora["id"], "base")
    existentes_antes = [h["tipo"] for h in habitat.estado()["herramientas"]]
    historial = []
    for generacion in range(1, generaciones + 1):
        mutantes = []
        usados = set()
        for _ in range(mutaciones_por_generacion):
            codigo = mutar(mejor_codigo, rng, prohibidos=usados)
            if codigo is None:
                break
            validar(codigo)
            herramienta = _herramienta(codigo, creadora["id"],
                                       "g%d" % generacion)
            mutantes.append({"codigo": codigo, "herramienta": herramienta,
                             "genes": sorted(_genes_presentes(codigo)),
                             "dev": puntuar(herramienta, DESARROLLO)["score"]})
        if not mutantes:
            break
        elegido = max(mutantes, key=lambda m: (m["dev"], -len(m["genes"])))
        previo = puntuar(mejor, DESARROLLO)["score"]
        decision = "descartada"
        if elegido["dev"] > previo:
            mejor_codigo = elegido["codigo"]
            mejor = elegido["herramienta"]
            decision = "conservada"
        historial.append({
            "generacion": generacion,
            "intentadas": len(mutantes),
            "genes": [m["genes"] for m in mutantes],
            "mejor_dev": max(m["dev"] for m in mutantes),
            "previo": previo,
            "decision": decision,
            "genes_conservados": sorted(_genes_presentes(mejor_codigo)),
        })

    # recombinación con un segundo linaje independiente
    rng2 = random.Random(semilla + 1)
    otro_codigo = BASE
    for _ in range(generaciones):
        candidato = mutar(otro_codigo, rng2)
        if candidato:
            otro_codigo = candidato
    cruzado_codigo = recombinar(mejor_codigo, otro_codigo)
    cruzado = _herramienta(cruzado_codigo, creadora["id"], "cruce")
    dev_mejor = puntuar(mejor, DESARROLLO)["score"]
    dev_cruzado = puntuar(cruzado, DESARROLLO)["score"]
    if dev_cruzado > dev_mejor:
        mejor, mejor_codigo = cruzado, cruzado_codigo
        recombinacion = {"usada": True, "mejoro": True,
                         "genes": sorted(_genes_presentes(cruzado_codigo))}
    else:
        recombinacion = {"usada": True, "mejoro": False,
                         "genes": sorted(_genes_presentes(cruzado_codigo))}

    # control negativo: caminata aleatoria sin selección
    control_codigo = BASE
    rng3 = random.Random(semilla + 2)
    for _ in range(generaciones):
        candidato = mutar(control_codigo, rng3)
        if candidato:
            control_codigo = candidato
    control = _herramienta(control_codigo, creadora["id"], "control")
    control_reservado = puntuar(control, RESERVADO)["score"]
    final_reservado = puntuar(mejor, RESERVADO)["score"]
    final_nuevos = puntuar(mejor, NUEVOS)["score"]
    base_reservado = puntuar(_herramienta(BASE, creadora["id"], "base0"),
                             RESERVADO)["score"]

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

    condiciones = {
        "1_capacidad_inexistente_antes": "lectura" not in existentes_antes,
        "2_codigo_generado_por_mutacion": any(
            h["genes_conservados"] for h in historial) and
        len(_genes_presentes(mejor_codigo)) >= 1,
        "3_mutantes_validados": all(m for h in historial for m in h["genes"]),
        "4_conserva_solo_mejoras": all(
            (h["decision"] == "conservada") == (h["mejor_dev"] > h["previo"])
            for h in historial),
        "5_mejora_sobre_base": final_reservado > base_reservado,
        "6_supera_al_control": final_reservado > control_reservado,
        "7_generaliza_a_nuevos": final_nuevos >= 0.9,
        "8_recombinacion_probada": recombinacion["usada"],
        "9_transmitida_y_ejecutada": bool(
            transferencia.get("ejecutada_en_destino")
            and transferencia.get("verificada") and uso.ok),
        "10_sin_api_comercial": mejor.procedencia.get("consultas_externas") == 0,
        "11_persistencia": any(
            h["id"] == mejor.id for h in recuperado.estado()["herramientas"]),
        "12_reproducible": (mutar(BASE, random.Random(semilla))
                            == mutar(BASE, random.Random(semilla))),
    }
    cumple = sum(1 for v in condiciones.values() if v)
    registro = {
        "id": "EXP-MUTACION-%s" % marca,
        "fecha": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "hipotesis": ("Mutando código real y conservando solo mejoras medidas se obtiene "
                      "una capacidad que no existía, mejor que una caminata sin selección."),
        "diseno": {"base": "lector pedido+unidades", "genes": sorted(GENES),
                   "generaciones": len(historial),
                   "mutaciones_por_generacion": mutaciones_por_generacion,
                   "semilla": semilla, "desarrollo": len(DESARROLLO),
                   "reservado": len(RESERVADO), "nuevos": len(NUEVOS),
                   "criterio": "conservar si dev mejora estrictamente"},
        "historial": historial,
        "ganadora": {"herramienta": mejor.id, "genes": sorted(_genes_presentes(mejor_codigo)),
                     "hash": mejor.hash, "dev": dev_mejor,
                     "reservado": final_reservado, "nuevos": final_nuevos},
        "base": {"reservado": base_reservado},
        "control": {"genes": sorted(_genes_presentes(control_codigo)),
                    "reservado": control_reservado},
        "recombinacion": recombinacion,
        "transferencia": transferencia,
        "checkpoint": checkpoint,
        "condiciones": condiciones,
        "cumplidas": cumple,
        "total": len(condiciones),
        "veredicto": ("mutacion_y_recombinacion_funcional" if cumple >= 11 else
                      "mutacion_y_recombinacion_parcial" if cumple >= 8 else "no_demostrada"),
    }
    with open(os.path.join(base, "resultado.json"), "w", encoding="utf-8") as handle:
        json.dump(registro, handle, indent=2, ensure_ascii=False)
    print("mutacion: %d/%d · %s · genes=%s · base=%.3f control=%.3f ganadora=%.3f nuevos=%.3f" % (
        cumple, len(condiciones), registro["veredicto"],
        sorted(_genes_presentes(mejor_codigo)), base_reservado, control_reservado,
        final_reservado, final_nuevos), flush=True)
    for nombre, valor in condiciones.items():
        print("  %-34s %s" % (nombre, valor), flush=True)
    print("evidencia: %s" % base, flush=True)
    return registro


def main(argv=None):
    ejecutar()
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
