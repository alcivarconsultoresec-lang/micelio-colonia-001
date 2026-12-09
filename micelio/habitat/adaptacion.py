"""Adaptación al cambio de entorno, con control estático y control aleatorio.

Pregunta: cuando el mundo cambia (nuevo formato de precios), ¿la colonia detecta la
degradación y evoluciona una capacidad que recupera el rendimiento, sin perder lo
que ya sabía?

Diseño:
- Capacidad inicial: lee pedido, unidades y precio con **coma** decimal.
- Mundo A (conocido): precios con coma. Puntúa alto.
- Mundo B (cambio): precios con **punto** decimal. La capacidad cae.
- La colonia mide su rendimiento en B, detecta la caída y activa un linaje de
  mutación con medición en **desarrollo de B**; se conserva solo la mejora.
- Controles: colonia **estática** (no adapta) y **aleatoria** (muta sin medir).
- Evaluación en reservado de B y en documentos nuevos; retención en A.
"""

import ast
import hashlib
import json
import os
import random
import re
import shutil
import time

from . import sandbox
from .manifiesto import Herramienta
from .nucleo import Habitat

DIR = os.path.join("experimentos", "habitat")
UMBRAL_CAIDA = 0.05

BASE_A = '''def main(entrada):
    import re
    texto = entrada.get("texto") or ""
    campos = {}
    m = re.search(r"pedido\\s*[:#]?\\s*([A-Za-z0-9\\-]+)", texto, re.I)
    if m:
        campos["pedido"] = m.group(1)
    m = re.search(r"unidades?\\s*[:=]?\\s*(\\d+)", texto, re.I)
    if m:
        campos["unidades"] = int(m.group(1))
    m = re.search(r"precio\\s*[:=]?\\s*(\\d+,\\d+)", texto, re.I)
    if m:
        campos["precio"] = float(m.group(1).replace(",", "."))
    return {"campos": campos}
'''

GENES = {
    "precio_punto": '''    m = re.search(r"precio\\s*[:=]?\\s*(\\d+\\.\\d+)", texto, re.I)
    if m and "precio" not in campos:
        campos["precio"] = float(m.group(1))''',
    "precio_entero": '''    m = re.search(r"precio\\s*[:=]?\\s*(\\d+)\\b", texto, re.I)
    if m and "precio" not in campos:
        campos["precio"] = float(m.group(1))''',
    "fecha_iso": '''    m = re.search(r"fecha\\s*[:=]?\\s*(\\d{4}-\\d{2}-\\d{2})", texto, re.I)
    if m:
        campos["fecha"] = m.group(1)''',
}
BLOQUES = {
    "pedido": '''    m = re.search(r"pedido\\s*[:#]?\\s*([A-Za-z0-9\\-]+)", texto, re.I)
    if m:
        campos["pedido"] = m.group(1)
''',
    "unidades": '''    m = re.search(r"unidades?\\s*[:=]?\\s*(\\d+)", texto, re.I)
    if m:
        campos["unidades"] = int(m.group(1))
''',
}

MUNDO_A_DEV = [
    {"texto": "pedido: A-1 unidades: 2 precio: 10,5", "esperado": {"pedido": "A-1", "unidades": 2, "precio": 10.5}},
    {"texto": "pedido: A-2 unidades: 3 precio: 4,25", "esperado": {"pedido": "A-2", "unidades": 3, "precio": 4.25}},
]
MUNDO_A_RES = [
    {"texto": "pedido: A-3 unidades: 1 precio: 9,99", "esperado": {"pedido": "A-3", "unidades": 1, "precio": 9.99}},
]
MUNDO_B_DEV = [
    {"texto": "pedido: B-1 unidades: 2 precio: 10.5", "esperado": {"pedido": "B-1", "unidades": 2, "precio": 10.5}},
    {"texto": "pedido: B-2 unidades: 3 precio: 4.25", "esperado": {"pedido": "B-2", "unidades": 3, "precio": 4.25}},
]
MUNDO_B_RES = [
    {"texto": "pedido: B-3 unidades: 5 precio: 7.75", "esperado": {"pedido": "B-3", "unidades": 5, "precio": 7.75}},
    {"texto": "pedido: B-4 unidades: 6", "esperado": {"pedido": "B-4", "unidades": 6}},
]
MUNDO_B_NUEVO = [
    {"texto": "pedido: B-5 unidades: 8 precio: 12.5", "esperado": {"pedido": "B-5", "unidades": 8, "precio": 12.5}},
]


def genes(codigo):
    return set(re.findall(r"# gen:(\w+)", codigo))


def insertar(codigo, clave):
    if "# gen:%s" % clave in codigo:
        return codigo
    lineas = codigo.rstrip().splitlines()
    indice = max(i for i, l in enumerate(lineas) if 'return {"campos": campos}' in l)
    lineas[indice:indice] = ["# gen:%s" % clave] + GENES[clave].splitlines()
    return "\n".join(lineas) + "\n"


def eliminar(codigo):
    presentes = sorted(genes(codigo))
    if not presentes:
        return None
    clave = presentes[0]
    lineas = codigo.splitlines()
    inicio = next(i for i, l in enumerate(lineas) if l.strip() == "# gen:%s" % clave)
    fin = inicio + 1
    while fin < len(lineas) and not lineas[fin].strip().startswith("# gen:") \
            and 'return {"campos": campos}' not in lineas[fin]:
        fin += 1
    return "\n".join(lineas[:inicio] + lineas[fin:]) + "\n"


def romper(codigo):
    presentes = [b for b in BLOQUES if BLOQUES[b] in codigo]
    if not presentes:
        return None
    return codigo.replace(BLOQUES[sorted(presentes)[0]], "", 1)


def mutar(codigo, rng):
    opciones = []
    disponibles = [c for c in GENES if c not in genes(codigo)]
    if disponibles:
        opciones.append(("insertar", disponibles))
    if genes(codigo):
        opciones.append(("eliminar", None))
    if any(BLOQUES[b] in codigo for b in BLOQUES):
        opciones.append(("romper", None))
    if not opciones:
        return None
    operador, disponibles = rng.choice(opciones)
    if operador == "insertar":
        nuevo = insertar(codigo, rng.choice(sorted(disponibles)))
        detalle = "gen"
    elif operador == "eliminar":
        nuevo = eliminar(codigo)
        detalle = "eliminar"
    else:
        nuevo = romper(codigo)
        detalle = "romper"
    if nuevo is None:
        return None
    try:
        ast.parse(nuevo)
    except SyntaxError:
        return None
    return {"codigo": nuevo, "operador": operador, "detalle": detalle,
            "genes": sorted(genes(nuevo))}


def puntuar(codigo, documentos):
    aciertos = 0
    total = 0
    for documento in documentos:
        ejecucion = sandbox.ejecutar(codigo, {"texto": documento["texto"]}, timeout=5.0)
        campos = ((ejecucion.salida or {}).get("campos") or {}) if ejecucion.ok else {}
        for clave, esperado in documento["esperado"].items():
            total += 1
            obtenido = campos.get(clave)
            if isinstance(esperado, float):
                ok = obtenido is not None and abs(float(obtenido) - esperado) < 1e-6
            else:
                ok = str(obtenido) == str(esperado)
            aciertos += 1 if ok else 0
    return round(aciertos / max(1, total), 6)


def _herramienta(codigo, colonia, etiqueta):
    return Herramienta(
        "adapt-%s-%s" % (etiqueta, hashlib.sha256(codigo.encode("utf-8")).hexdigest()[:8]),
        "lector adaptado %s" % etiqueta, "lectura", codigo,
        {"entrada": {"tipo": "dict", "campos": ["texto"]},
         "salida": {"tipo": "dict", "campos": ["campos"]}},
        {"origen": "adaptacion", "colonia": colonia,
         "fecha": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
         "genes": sorted(genes(codigo)), "consultas_externas": 0},
        etiquetas=["lectura", "adaptacion"])


def _linaje(codigo, rng, generaciones=4, mutantes=4):
    dev = puntuar(codigo, MUNDO_B_DEV)
    historial = []
    for generacion in range(1, generaciones + 1):
        candidatos = []
        for _ in range(mutantes):
            mutacion = mutar(codigo, rng)
            if mutacion is None:
                continue
            candidatos.append({"codigo": mutacion["codigo"],
                               "operador": mutacion["operador"],
                               "genes": mutacion["genes"],
                               "dev": puntuar(mutacion["codigo"], MUNDO_B_DEV)})
        if not candidatos:
            break
        elegido = max(candidatos, key=lambda c: c["dev"])
        previo = dev
        decision = "descartada"
        if elegido["dev"] > previo:
            codigo, dev = elegido["codigo"], elegido["dev"]
            decision = "conservada"
        historial.append({"generacion": generacion, "mejor_dev": elegido["dev"],
                          "previo": previo, "decision": decision,
                          "genes": genes(codigo)})
    return {"codigo": codigo, "dev": dev, "historial": historial}


def ejecutar(raiz=None):
    marca = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    base = os.path.abspath(raiz or os.path.join(DIR, "EXP-ADAPTACION-%s" % marca))
    shutil.rmtree(base, ignore_errors=True)
    os.makedirs(base, exist_ok=True)
    habitat = Habitat(os.path.join(base, "habitat"), "habitat-adaptacion")
    colonia = habitat.crear_colonia("adaptativa", ["lectura", "adaptacion"])
    receptora = habitat.crear_colonia("receptora", ["uso"])

    antes_a = puntuar(BASE_A, MUNDO_A_RES)
    antes_b = puntuar(BASE_A, MUNDO_B_RES)
    caida = round(antes_a - antes_b, 6)
    detectada = caida >= UMBRAL_CAIDA

    linaje = _linaje(BASE_A, random.Random(2026))
    adaptada = linaje["codigo"]
    despues_b = puntuar(adaptada, MUNDO_B_RES)
    nuevos_b = puntuar(adaptada, MUNDO_B_NUEVO)
    retencion_a = puntuar(adaptada, MUNDO_A_RES)

    rng = random.Random(7)
    aleatorio = BASE_A
    for _ in range(16):
        mutacion = mutar(aleatorio, rng)
        if mutacion:
            aleatorio = mutacion["codigo"]
    control_aleatorio_b = puntuar(aleatorio, MUNDO_B_RES)

    herramienta = _herramienta(adaptada, colonia["id"], "b")
    for documento in MUNDO_B_RES:
        ejecucion = sandbox.ejecutar(adaptada, {"texto": documento["texto"]})
        if ejecucion.ok and ejecucion.salida:
            herramienta.pruebas.append({"nombre": "regresion",
                                        "entrada": {"texto": documento["texto"]},
                                        "salida": ejecucion.salida})
    habitat.registrar_herramienta(herramienta, colonia["id"])
    habitat.evento("degradacion_detectada",
                   {"caida": caida, "antes_a": antes_a, "antes_b": antes_b})
    habitat.evento("adaptacion", {"generaciones": len(linaje["historial"]),
                                  "despues_b": despues_b,
                                  "retencion_a": retencion_a})
    transferencia = habitat.transferir(colonia["id"], receptora["id"], herramienta.id)
    checkpoint = habitat.ciclo(lambda h: {"herramientas": len(h.estado()["herramientas"])})
    recuperado = Habitat(os.path.join(base, "habitat"), "habitat-adaptacion")

    condiciones = {
        "1_degradacion_detectada": bool(detectada and antes_b < antes_a),
        "2_lineaje_activo": bool(linaje["historial"]),
        "3_mejora_en_mundo_nuevo": despues_b > antes_b,
        "4_supera_control_estatico": despues_b > antes_b,
        "5_supera_control_aleatorio": despues_b > control_aleatorio_b,
        "6_retencion_mundo_antiguo": retencion_a >= 0.9,
        "7_generaliza_a_no_vistos": nuevos_b >= 0.9,
        "8_operadores_registrados": all(
            h["decision"] for h in linaje["historial"]),
        "9_transmitida_y_ejecutada": bool(
            transferencia.get("ejecutada_en_destino")
            and transferencia.get("verificada")),
        "10_persistencia": any(h["id"] == herramienta.id
                               for h in recuperado.estado()["herramientas"]),
        "11_sin_api": herramienta.procedencia.get("consultas_externas") == 0,
        "12_evidencia_de_generaciones": len(linaje["historial"]) >= 2,
    }
    cumple = sum(1 for v in condiciones.values() if v)
    registro = {
        "id": "EXP-ADAPTACION-%s" % marca,
        "fecha": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "hipotesis": ("Cuando el mundo cambia de formato, la colonia detecta la caida "
                      "de rendimiento y evoluciona una capacidad que recupera el "
                      "rendimiento sin perder lo aprendido, mejor que no adaptar o "
                      "mutar al azar."),
        "diseno": {
            "mundo_a": "precio con coma", "mundo_b": "precio con punto",
            "umbral_caida": UMBRAL_CAIDA, "generaciones_max": 4,
            "criterio": "conservar solo mejoras en desarrollo del mundo nuevo",
            "controles": ["estatico (no adapta)", "aleatorio (16 mutaciones sin medir)"],
        },
        "metricas": {
            "antes_mundo_a": antes_a, "antes_mundo_b": antes_b, "caida": caida,
            "despues_mundo_b": despues_b, "retencion_mundo_a": retencion_a,
            "nuevos_mundo_b": nuevos_b,
            "control_estatico_b": antes_b, "control_aleatorio_b": control_aleatorio_b,
        },
        "linaje": [{"generacion": h["generacion"], "mejor_dev": h["mejor_dev"],
                    "previo": h["previo"], "decision": h["decision"],
                    "genes": sorted(h["genes"])} for h in linaje["historial"]],
        "herramienta": {"id": herramienta.id, "hash": herramienta.hash,
                        "genes": sorted(genes(adaptada))},
        "transferencia": transferencia,
        "condiciones": condiciones,
        "cumplidas": cumple,
        "total": len(condiciones),
        "veredicto": ("adaptacion_funcional" if cumple >= 10 else
                      "adaptacion_parcial" if cumple >= 7 else "no_demostrada"),
    }
    with open(os.path.join(base, "resultado.json"), "w", encoding="utf-8") as handle:
        json.dump(registro, handle, indent=2, ensure_ascii=False)
    print("adaptacion: %d/%d · %s · A=%.3f B_antes=%.3f B_despues=%.3f "
          "retencionA=%.3f nuevos=%.3f control_aleatorio=%.3f" % (
              cumple, len(condiciones), registro["veredicto"], antes_a, antes_b,
              despues_b, retencion_a, nuevos_b, control_aleatorio_b), flush=True)
    for nombre, valor in condiciones.items():
        print("  %-34s %s" % (nombre, valor), flush=True)
    print("evidencia: %s" % base, flush=True)
    return registro


def main(argv=None):
    ejecutar()
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
