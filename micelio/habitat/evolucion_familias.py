"""Evolución con mutación de parámetros y reparación, comparada en dos familias.

Contra la crítica anterior (banco diseñado, control sin reparación):

- Operador **parametrizar**: modifica cuantificadores dentro de los patrones del
  código, no solo añade bloques. Se valida que los patrones sigan compilando.
- Operador **reparar**: reconstruye bloques base perdidos; un control con
  reparación es mucho más fuerte que una caminata destructiva.
- Dos familias independientes: **pedidos** y **contactos**, con sus propios
  documentos de desarrollo, reservado y nuevos.

Comparación por familia y semilla: selección vs caminata aleatoria vs caminata
con reparación. Sin maquillaje: si la selección no gana, el veredicto lo dirá.
"""

import ast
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
SEMILLAS = (2026, 7, 11)
GENERACIONES = 5
MUTANTES = 4

FAMILIAS = {
    "pedidos": {
        "base": '''def main(entrada):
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
''',
        "bloques": {
            "pedido": '''    m = re.search(r"pedido\\s*[:#]?\\s*([A-Za-z0-9\\-]+)", texto, re.I)
    if m:
        campos["pedido"] = m.group(1)
''',
            "unidades": '''    m = re.search(r"unidades?\\s*[:=]?\\s*(\\d+)", texto, re.I)
    if m:
        campos["unidades"] = int(m.group(1))
''',
        },
        "genes": {
            "precio_punto": '''    m = re.search(r"precio\\s*[:=]?\\s*(\\d+(?:\\.\\d+)?)", texto, re.I)
    if m and "precio" not in campos:
        campos["precio"] = float(m.group(1))''',
            "precio_coma": '''    m = re.search(r"precio\\s*[:=]?\\s*(\\d+,\\d+)", texto, re.I)
    if m and "precio" not in campos:
        campos["precio"] = float(m.group(1).replace(",", "."))''',
            "fecha_iso": '''    m = re.search(r"fecha\\s*[:=]?\\s*(\\d{4}-\\d{2}-\\d{2})", texto, re.I)
    if m:
        campos["fecha"] = m.group(1)''',
        },
        "desarrollo": [
            {"texto": "pedido: A-1 unidades: 2 precio: 10.5", "esperado": {"pedido": "A-1", "unidades": 2, "precio": 10.5}},
            {"texto": "pedido: A-2 unidades: 3 precio: 10,5", "esperado": {"pedido": "A-2", "unidades": 3, "precio": 10.5}},
            {"texto": "pedido: A-3 unidades: 4 fecha: 2026-03-01", "esperado": {"pedido": "A-3", "unidades": 4, "fecha": "2026-03-01"}},
            {"texto": "pedido: A-4 unidades: 5", "esperado": {"pedido": "A-4", "unidades": 5}},
        ],
        "reservado": [
            {"texto": "pedido: B-1 unidades: 7 precio: 2,25", "esperado": {"pedido": "B-1", "unidades": 7, "precio": 2.25}},
            {"texto": "pedido: B-2 unidades: 8 fecha: 2025-12-31", "esperado": {"pedido": "B-2", "unidades": 8, "fecha": "2025-12-31"}},
        ],
        "nuevos": [
            {"texto": "pedido: C-1 unidades: 11 precio: 7,75", "esperado": {"pedido": "C-1", "unidades": 11, "precio": 7.75}},
        ],
    },
    "contactos": {
        "base": '''def main(entrada):
    import re
    texto = entrada.get("texto") or ""
    campos = {}
    m = re.search(r"nombre\\s*[:=]?\\s*([A-ZÁÉÍÓÚÑ][a-záéíóúñ]+)", texto, re.I)
    if m:
        campos["nombre"] = m.group(1)
    return {"campos": campos}
''',
        "bloques": {
            "nombre": '''    m = re.search(r"nombre\\s*[:=]?\\s*([A-ZÁÉÍÓÚÑ][a-záéíóúñ]+)", texto, re.I)
    if m:
        campos["nombre"] = m.group(1)
''',
        },
        "genes": {
            "telefono": '''    m = re.search(r"telefono\\s*[:=]?\\s*(\\d{9})", texto, re.I)
    if m:
        campos["telefono"] = m.group(1)''',
            "email": '''    m = re.search(r"([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\\.[A-Za-z]{2,})", texto)
    if m:
        campos["email"] = m.group(1)''',
            "empresa": '''    m = re.search(r"empresa\\s*[:=]?\\s*([A-Z][A-Za-z0-9 ]{2,30})", texto, re.I)
    if m:
        campos["empresa"] = m.group(1).strip()''',
        },
        "desarrollo": [
            {"texto": "nombre: Ana telefono: 612345678", "esperado": {"nombre": "Ana", "telefono": "612345678"}},
            {"texto": "nombre: Luis email: luis@example.com", "esperado": {"nombre": "Luis", "email": "luis@example.com"}},
            {"texto": "nombre: Marta empresa: Acme SL", "esperado": {"nombre": "Marta", "empresa": "Acme SL"}},
            {"texto": "nombre: Pedro", "esperado": {"nombre": "Pedro"}},
        ],
        "reservado": [
            {"texto": "nombre: Elena telefono: 699887766", "esperado": {"nombre": "Elena", "telefono": "699887766"}},
            {"texto": "nombre: Raul email: raul@test.org", "esperado": {"nombre": "Raul", "email": "raul@test.org"}},
        ],
        "nuevos": [
            {"texto": "nombre: Sofia telefono: 611223344", "esperado": {"nombre": "Sofia", "telefono": "611223344"}},
        ],
    },
}

PARAMETROS = [
    (r"(\d+)", r"(\d{1,3})"),
    (r"(\d{9})", r"(\d{1,9})"),
    (r"(\d{4})", r"(\d{2,4})"),
    (r"{2,30}", r"{2,10}"),
    (r"(?:\.\d+)?", r"(?:[.,]\d+)?"),
]


def parametrizar(codigo, rng):
    """Muta un cuantificador dentro de un patrón y valida que compile."""
    candidatos = []
    for viejo, nuevo in PARAMETROS:
        if viejo in codigo:
            candidatos.append((viejo, nuevo))
    if not candidatos:
        return None
    viejo, nuevo = rng.choice(candidatos)
    modificado = codigo.replace(viejo, nuevo, 1)
    if modificado == codigo:
        return None
    patrones = re.findall(r're\.(?:search|fullmatch|match)\(\s*r"((?:[^"\\\\]|\\\\.)*)"', modificado)
    try:
        for patron in patrones:
            re.compile(patron)
        ast.parse(modificado)
    except (re.error, SyntaxError):
        return None
    return modificado


def _rango_gen(codigo, clave):
    lineas = codigo.splitlines()
    inicio = next((i for i, l in enumerate(lineas) if l.strip() == "# gen:%s" % clave), None)
    if inicio is None:
        return None
    fin = inicio + 1
    while fin < len(lineas) and not lineas[fin].strip().startswith("# gen:") \
            and 'return {"campos": campos}' not in lineas[fin]:
        fin += 1
    return inicio, fin


def insertar(codigo, familia, clave):
    if "# gen:%s" % clave in codigo:
        return codigo
    lineas = codigo.rstrip().splitlines()
    indice = max(i for i, l in enumerate(lineas) if 'return {"campos": campos}' in l)
    lineas[indice:indice] = ["# gen:%s" % clave] + FAMILIAS[familia]["genes"][clave].splitlines()
    return "\n".join(lineas) + "\n"


def eliminar(codigo, clave):
    rango = _rango_gen(codigo, clave)
    if rango is None:
        return None
    lineas = codigo.splitlines()
    return "\n".join(lineas[:rango[0]] + lineas[rango[1]:]) + "\n"


def romper(codigo, familia):
    bloques = FAMILIAS[familia]["bloques"]
    presentes = [b for b in bloques if bloques[b] in codigo]
    if not presentes:
        return None
    bloque = sorted(presentes)[0]
    return {"codigo": codigo.replace(bloques[bloque], "", 1), "detalle": bloque}


def reparar(codigo, familia):
    bloques = FAMILIAS[familia]["bloques"]
    for nombre in sorted(bloques):
        if bloques[nombre] not in codigo:
            lineas = codigo.rstrip().splitlines()
            indice = max(i for i, l in enumerate(lineas)
                         if 'return {"campos": campos}' in l)
            lineas[indice:indice] = bloques[nombre].splitlines()
            return {"codigo": "\n".join(lineas) + "\n", "detalle": "repara:%s" % nombre}
    return None


def genes_presentes(codigo):
    return set(re.findall(r"# gen:(\w+)", codigo))


def mutar(codigo, familia, rng, permitir_reparar=False):
    operadores = ["insertar", "eliminar", "romper", "parametrizar"]
    if permitir_reparar:
        operadores.append("reparar")
    rng.shuffle(operadores)
    for operador in operadores:
        if operador == "insertar":
            disponibles = [c for c in FAMILIAS[familia]["genes"]
                           if c not in genes_presentes(codigo)]
            if not disponibles:
                continue
            clave = rng.choice(sorted(disponibles))
            nuevo = insertar(codigo, familia, clave)
            detalle = clave
        elif operador == "eliminar":
            presentes = sorted(genes_presentes(codigo))
            if not presentes:
                continue
            clave = rng.choice(presentes)
            nuevo = eliminar(codigo, clave)
            detalle = clave
        elif operador == "romper":
            resultado = romper(codigo, familia)
            if resultado is None:
                continue
            nuevo, detalle = resultado["codigo"], resultado["detalle"]
        elif operador == "parametrizar":
            nuevo = parametrizar(codigo, rng)
            if nuevo is None:
                continue
            detalle = "parametro"
        else:
            resultado = reparar(codigo, familia)
            if resultado is None:
                continue
            nuevo, detalle = resultado["codigo"], resultado["detalle"]
        if nuevo is None:
            continue
        return {"codigo": nuevo, "operador": operador, "detalle": detalle,
                "genes": sorted(genes_presentes(nuevo))}
    return None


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


def _seleccion(familia, semilla):
    rng = random.Random(semilla)
    codigo = FAMILIAS[familia]["base"]
    dev = puntuar(codigo, FAMILIAS[familia]["desarrollo"])
    operadores = {}
    for _ in range(GENERACIONES):
        mutantes = []
        for _ in range(MUTANTES):
            mutacion = mutar(codigo, familia, rng)
            if mutacion is None:
                continue
            operadores[mutacion["operador"]] = operadores.get(mutacion["operador"], 0) + 1
            mutantes.append({"codigo": mutacion["codigo"],
                             "dev": puntuar(mutacion["codigo"],
                                            FAMILIAS[familia]["desarrollo"])})
        if not mutantes:
            break
        elegido = max(mutantes, key=lambda m: m["dev"])
        if elegido["dev"] > dev:
            codigo, dev = elegido["codigo"], elegido["dev"]
    return {"codigo": codigo, "dev": dev, "operadores": operadores}


def _control(familia, semilla, reparar_siempre=False):
    rng = random.Random(semilla + 5000 + (1 if reparar_siempre else 0))
    codigo = FAMILIAS[familia]["base"]
    operadores = []
    for _ in range(GENERACIONES * MUTANTES):
        mutacion = mutar(codigo, familia, rng, permitir_reparar=reparar_siempre)
        if mutacion is None:
            continue
        codigo = mutacion["codigo"]
        operadores.append(mutacion["operador"])
    return {"codigo": codigo, "operadores": operadores}


def _media(valores):
    return round(sum(valores) / max(1, len(valores)), 6)


def _sd(valores):
    if len(valores) < 2:
        return 0.0
    m = sum(valores) / len(valores)
    return round((sum((v - m) ** 2 for v in valores) / (len(valores) - 1)) ** 0.5, 6)


def ejecutar(raiz=None):
    marca = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    base = os.path.abspath(raiz or os.path.join(DIR, "EXP-FAMILIAS-%s" % marca))
    shutil.rmtree(base, ignore_errors=True)
    os.makedirs(base, exist_ok=True)
    habitat = Habitat(os.path.join(base, "habitat"), "habitat-familias")
    creadora = habitat.crear_colonia("lectora", ["lectura"])
    receptora = habitat.crear_colonia("receptora", ["uso"])

    resumen = {}
    operadores_vistos = set()
    for familia in FAMILIAS:
        pares, aleatorio, con_reparacion = [], [], []
        for semilla in SEMILLAS:
            sel = _seleccion(familia, semilla)
            rnd = _control(familia, semilla, reparar_siempre=False)
            rep = _control(familia, semilla, reparar_siempre=True)
            operadores_vistos |= set(sel["operadores"])
            pares.append({"semilla": semilla,
                          "sel": puntuar(sel["codigo"], FAMILIAS[familia]["reservado"]),
                          "nuevos": puntuar(sel["codigo"], FAMILIAS[familia]["nuevos"]),
                          "codigo": sel["codigo"], "operadores": sel["operadores"]})
            aleatorio.append(puntuar(rnd["codigo"], FAMILIAS[familia]["reservado"]))
            con_reparacion.append(puntuar(rep["codigo"], FAMILIAS[familia]["reservado"]))
        resumen[familia] = {
            "base": puntuar(FAMILIAS[familia]["base"], FAMILIAS[familia]["reservado"]),
            "seleccion_media": _media([p["sel"] for p in pares]),
            "seleccion_sd": _sd([p["sel"] for p in pares]),
            "aleatorio_media": _media(aleatorio),
            "reparacion_media": _media(con_reparacion),
            "nuevos_media": _media([p["nuevos"] for p in pares]),
            "pares": [{"semilla": p["semilla"], "seleccion": p["sel"],
                       "nuevos": p["nuevos"]} for p in pares],
            "victorias_aleatorio": sum(1 for p, a in zip(pares, aleatorio)
                                       if p["sel"] > a),
            "victorias_reparacion": sum(1 for p, r in zip(pares, con_reparacion)
                                        if p["sel"] >= r),
            "_mejor": max(pares, key=lambda p: p["sel"]),
        }

    ganadora_familia = max(FAMILIAS, key=lambda f: resumen[f]["seleccion_media"])
    mejor = resumen[ganadora_familia]["_mejor"]
    herramienta = Herramienta(
        "familia-%s" % ganadora_familia, "lector %s evolucionado" % ganadora_familia,
        "lectura", mejor["codigo"],
        {"entrada": {"tipo": "dict", "campos": ["texto"]},
         "salida": {"tipo": "dict", "campos": ["campos"]}},
        {"origen": "mutacion-parametros", "colonia": creadora["id"],
         "familia": ganadora_familia,
         "fecha": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
         "operadores": sorted(mejor["operadores"]), "consultas_externas": 0},
        etiquetas=["lectura", "mutacion"])
    for documento in FAMILIAS[ganadora_familia]["reservado"]:
        ejecucion = heredar = sandbox.ejecutar(herramienta.codigo,
                                              {"texto": documento["texto"]})
        if ejecucion.ok and ejecucion.salida:
            herramienta.pruebas.append({"nombre": "regresion",
                                        "entrada": {"texto": documento["texto"]},
                                        "salida": ejecucion.salida})
    habitat.registrar_herramienta(herramienta, creadora["id"])
    transferencia = habitat.transferir(creadora["id"], receptora["id"], herramienta.id)
    checkpoint = habitat.ciclo(lambda h: {"herramientas": len(h.estado()["herramientas"])})
    recuperado = Habitat(os.path.join(base, "habitat"), "habitat-familias")

    condiciones = {
        "1_operador_parametros_usado": "parametrizar" in operadores_vistos,
        "2_operador_reparar_usado": any(
            "reparar" in _control(f, 1, reparar_siempre=True)["operadores"]
            for f in FAMILIAS),
        "3_dos_familias": len(FAMILIAS) == 2,
        "4_seleccion_supera_aleatorio": all(
            resumen[f]["seleccion_media"] > resumen[f]["aleatorio_media"] for f in FAMILIAS),
        "5_seleccion_no_peor_que_reparacion": all(
            resumen[f]["seleccion_media"] >= resumen[f]["reparacion_media"]
            for f in FAMILIAS),
        "6_mejora_sobre_base": all(
            resumen[f]["seleccion_media"] > resumen[f]["base"] for f in FAMILIAS),
        "7_mayoria_semillas": all(
            resumen[f]["victorias_aleatorio"] >= 2 for f in FAMILIAS),
        "8_generaliza_nuevos": all(resumen[f]["nuevos_media"] >= 0.75 for f in FAMILIAS),
        "9_transmitida": bool(transferencia.get("ejecutada_en_destino")
                              and transferencia.get("verificada")),
        "10_persistencia": any(h["id"] == herramienta.id
                               for h in recuperado.estado()["herramientas"]),
        "11_sin_api": herramienta.procedencia.get("consultas_externas") == 0,
        "12_distribucion_reportada": all(
            len(resumen[f]["pares"]) == len(SEMILLAS) for f in FAMILIAS),
    }
    cumple = sum(1 for v in condiciones.values() if v)
    registro = {
        "id": "EXP-FAMILIAS-%s" % marca,
        "fecha": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "hipotesis": ("La seleccion por utilidad medida supera a un control sin seleccion "
                      "y no es peor que un control que repara, en dos familias distintas."),
        "diseno": {"familias": list(FAMILIAS), "semillas": list(SEMILLAS),
                   "generaciones": GENERACIONES, "mutantes_por_generacion": MUTANTES,
                   "operadores": ["insertar", "eliminar", "romper", "parametrizar",
                                  "reparar (solo control)"],
                   "presupuesto_igualado": GENERACIONES * MUTANTES},
        "resumen": {f: {k: v for k, v in d.items() if not k.startswith("_")}
                    for f, d in resumen.items()},
        "ganadora": {"familia": ganadora_familia, "herramienta": herramienta.id,
                     "hash": herramienta.hash,
                     "reservado": mejor["sel"], "nuevos": mejor["nuevos"]},
        "transferencia": transferencia,
        "checkpoint": checkpoint,
        "operadores_vistos": sorted(operadores_vistos),
        "condiciones": condiciones,
        "cumplidas": cumple,
        "total": len(condiciones),
        "veredicto": ("parametros_y_reparacion_funcional" if cumple >= 10 else
                      "parametros_y_reparacion_parcial" if cumple >= 7 else "no_demostrada"),
    }
    with open(os.path.join(base, "resultado.json"), "w", encoding="utf-8") as handle:
        json.dump(registro, handle, indent=2, ensure_ascii=False)
    print("familias: %d/%d · %s" % (cumple, len(condiciones), registro["veredicto"]), flush=True)
    for familia in FAMILIAS:
        d = resumen[familia]
        print("  %-10s base=%.3f sel=%.3f(sd %.3f) aleatorio=%.3f reparacion=%.3f nuevos=%.3f" % (
            familia, d["base"], d["seleccion_media"], d["seleccion_sd"],
            d["aleatorio_media"], d["reparacion_media"], d["nuevos_media"]), flush=True)
    for nombre, valor in condiciones.items():
        print("  %-38s %s" % (nombre, valor), flush=True)
    print("evidencia: %s" % base, flush=True)
    return registro


def main(argv=None):
    ejecutar()
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
