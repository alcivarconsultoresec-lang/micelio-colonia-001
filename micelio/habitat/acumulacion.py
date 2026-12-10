"""Acumulación de capacidades con convergencia, multi-familia y novedad medida.

Reglas (pre-registradas):

- **Aceptación**: mejora estricta en desarrollo y reservado no peor.
- **Convergencia**: se detiene la familia cuando hay 4 rechazos consecutivos
  (no se ejecuta para siempre buscando actividad) o al llegar a 8 ciclos.
- **Novedad**: al aceptar, se calcula si la combinación de genes no existía en
  ningún antecesor del linaje (novedad estructural) y la distancia de Jaccard
  respecto a la mejor versión anterior. Se registra el valor; no se usa para
  seleccionar (evita premiar novedad sin utilidad).
- **Multi-familia**: `pedidos` y `contactos` en el mismo registro persistente.

El registro vive en la rama `estado` y crece entre ejecuciones.
"""

import argparse
import hashlib
import json
import os
import random
import time

from . import evolucion_familias as ef

DIR = os.path.join("experimentos", "habitat")
FAMILIAS_ACTIVAS = ("pedidos", "contactos")
MAX_RECHAZOS = 4
MAX_CICLOS = 12
INTENTOS_POR_CICLO = 8


def _ahora():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _hash(codigo):
    return hashlib.sha256(codigo.encode("utf-8")).hexdigest()


def cargar(ruta):
    if ruta and os.path.exists(ruta):
        try:
            with open(ruta, "r", encoding="utf-8") as handle:
                datos = json.load(handle)
            datos.setdefault("capacidades", [])
            datos.setdefault("historial", [])
            return datos
        except (OSError, json.JSONDecodeError):
            pass
    return {"version": 1, "capacidades": [], "historial": []}


def guardar(registro, ruta):
    os.makedirs(os.path.dirname(ruta) or ".", exist_ok=True)
    temporal = ruta + ".tmp"
    with open(temporal, "w", encoding="utf-8") as handle:
        json.dump(registro, handle, indent=2, ensure_ascii=False)
    os.replace(temporal, ruta)
    return ruta


def _familiares(registro, familia):
    return [c for c in registro["capacidades"] if c.get("familia") == familia]


def _mejor(registro, familia):
    familiares = _familiares(registro, familia)
    if not familiares:
        return None
    return max(familiares, key=lambda c: (c.get("dev") or 0.0, c.get("version") or 0))


def _sembrar(registro, familia):
    base = ef.FAMILIAS[familia]["base"]
    capacidad = {
        "id": "cap-%s-v1" % familia, "familia": familia, "version": 1,
        "codigo": base, "hash": "base",
        "genes": sorted(ef.genes_presentes(base)),
        "dev": ef.puntuar(base, ef.FAMILIAS[familia]["desarrollo"]),
        "reservado": ef.puntuar(base, ef.FAMILIAS[familia]["reservado"]),
        "nuevos": ef.puntuar(base, ef.FAMILIAS[familia]["nuevos"]),
        "padre": None, "operador": "base", "novedad": 0.0,
        "creada": _ahora(),
    }
    registro["capacidades"].append(capacidad)
    registro["historial"].append({"cuando": _ahora(), "evento": "semilla",
                                  "familia": familia, "capacidad": capacidad["id"]})
    return capacidad


def _ancestros(registro, capacidad):
    """Antecesores por cadena de padre, para medir novedad estructural."""
    por_id = {c["id"]: c for c in registro["capacidades"]}
    salida = []
    actual = capacidad.get("padre")
    vistos = set()
    while actual and actual in por_id and actual not in vistos:
        vistos.add(actual)
        salida.append(por_id[actual])
        actual = por_id[actual].get("padre")
    return salida


def _novedad(registro, propuesta, familia):
    genes = set(propuesta["genes"])
    combinaciones = {frozenset(c.get("genes") or []) for c in _familiares(registro, familia)}
    estructural = 0.0 if frozenset(genes) in combinaciones else 1.0
    mejor = _mejor(registro, familia)
    if mejor is None:
        return {"estructural": estructural, "jaccard": 1.0}
    previos = set(mejor.get("genes") or [])
    union = genes | previos
    jaccard = 1.0 if not union else round(1 - len(genes & previos) / len(union), 6)
    return {"estructural": estructural, "jaccard": jaccard}


def _proponer(registro, familia, rng):
    mejor = _mejor(registro, familia)
    codigo = mejor["codigo"]
    dev = mejor.get("dev") or 0.0
    propuesta = {"codigo": codigo, "dev": dev, "operador": "base",
                 "genes": sorted(ef.genes_presentes(codigo))}
    for _ in range(INTENTOS_POR_CICLO):
        mutacion = ef.mutar(codigo, familia, rng)
        if mutacion is None:
            continue
        candidato = ef.puntuar(mutacion["codigo"], ef.FAMILIAS[familia]["desarrollo"])
        if candidato > propuesta["dev"]:
            propuesta = {"codigo": mutacion["codigo"], "dev": candidato,
                         "operador": mutacion["operador"],
                         "genes": mutacion["genes"]}
    # recombinación con otra versión de la familia
    otras = [c for c in _familiares(registro, familia)
             if c.get("hash") != mejor.get("hash")]
    if otras:
        segunda = max(otras, key=lambda c: c.get("dev") or 0.0)
        codigo_cruce = ef.FAMILIAS[familia]["base"]
        for clave in sorted(set(ef.genes_presentes(mejor["codigo"]))
                            | set(ef.genes_presentes(segunda["codigo"]))):
            codigo_cruce = ef.insertar(codigo_cruce, familia, clave)
        dev_cruce = ef.puntuar(codigo_cruce, ef.FAMILIAS[familia]["desarrollo"])
        if dev_cruce > propuesta["dev"]:
            propuesta = {"codigo": codigo_cruce, "dev": dev_cruce,
                         "operador": "recombinar",
                         "genes": sorted(ef.genes_presentes(codigo_cruce)),
                         "padre2": segunda["id"]}
    return propuesta


def _ciclos_familia(registro, familia, semilla):
    if not _familiares(registro, familia):
        _sembrar(registro, familia)
    rng = random.Random(semilla + int(hashlib.sha256(familia.encode()).hexdigest()[:6], 16))
    ciclos = []
    rechazos = 0
    convergida = False
    for ciclo in range(1, MAX_CICLOS + 1):
        mejor = _mejor(registro, familia)
        propuesta = _proponer(registro, familia, rng)
        reservado = ef.puntuar(propuesta["codigo"], ef.FAMILIAS[familia]["reservado"])
        aceptada = (propuesta["dev"] > (mejor.get("dev") or 0.0)
                    and reservado >= (mejor.get("reservado") or 0.0))
        registro_ciclo = {"ciclo": ciclo, "dev_propuesto": propuesta["dev"],
                          "reservado_propuesto": reservado,
                          "dev_actual": mejor.get("dev"),
                          "aceptada": aceptada, "operador": propuesta["operador"]}
        if aceptada:
            novedad = _novedad(registro, propuesta, familia)
            version = max([c.get("version") or 0 for c in registro["capacidades"]] or [0]) + 1
            nueva = {
                "id": "cap-%s-v%d" % (familia, version), "familia": familia,
                "version": version, "codigo": propuesta["codigo"],
                "hash": _hash(propuesta["codigo"]), "genes": propuesta["genes"],
                "dev": propuesta["dev"], "reservado": reservado,
                "nuevos": ef.puntuar(propuesta["codigo"], ef.FAMILIAS[familia]["nuevos"]),
                "padre": mejor["id"], "padre2": propuesta.get("padre2"),
                "operador": propuesta["operador"], "novedad": novedad,
                "creada": _ahora(),
            }
            registro["capacidades"].append(nueva)
            registro["historial"].append({"cuando": _ahora(), "evento": "mejora",
                                          "familia": familia, "capacidad": nueva["id"],
                                          "desde": mejor["id"],
                                          "operador": propuesta["operador"],
                                          "novedad": novedad})
            registro_ciclo["aceptada_id"] = nueva["id"]
            registro_ciclo["novedad"] = novedad
            rechazos = 0
        else:
            rechazos += 1
            registro["historial"].append({"cuando": _ahora(), "evento": "rechazo",
                                          "familia": familia, "ciclo": ciclo,
                                          "dev_propuesto": propuesta["dev"],
                                          "reservado_propuesto": reservado})
            registro_ciclo["motivo"] = "sin mejora estricta o reservado peor"
        ciclos.append(registro_ciclo)
        if rechazos >= MAX_RECHAZOS:
            convergida = True
            break
    mejor_final = _mejor(registro, familia)
    aceptadas = [c for c in ciclos if c["aceptada"]]
    return {
        "familia": familia, "ciclos": ciclos, "convergida": convergida,
        "aceptadas": len(aceptadas), "rechazadas": sum(1 for c in ciclos if not c["aceptada"]),
        "dev_inicial": ciclos[0]["dev_actual"] if ciclos else None,
        "dev_final": mejor_final.get("dev"), "reservado_final": mejor_final.get("reservado"),
        "nuevos_final": mejor_final.get("nuevos"),
        "novedad_max": max([c.get("novedad", {}).get("estructural", 0.0)
                            for c in aceptadas] or [0.0]),
        "capacidades": len(_familiares(registro, familia)),
    }


def ejecutar(registro_ruta=None, evidencia_dir=None, semilla=2026):
    registro = cargar(registro_ruta)
    antes = len(registro["capacidades"])
    resumen = {familia: _ciclos_familia(registro, familia, semilla)
               for familia in FAMILIAS_ACTIVAS}
    registro["ultima_ejecucion"] = _ahora()
    registro["mejor_actual"] = {
        familia: {"id": _mejor(registro, familia)["id"],
                  "dev": _mejor(registro, familia).get("dev"),
                  "reservado": _mejor(registro, familia).get("reservado"),
                  "nuevos": _mejor(registro, familia).get("nuevos"),
                  "genes": _mejor(registro, familia).get("genes")}
        for familia in FAMILIAS_ACTIVAS}

    salida_evidencia = None
    if evidencia_dir:
        marca = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
        salida_evidencia = os.path.join(evidencia_dir, "EXP-ACUMULACION-%s" % marca)
        os.makedirs(salida_evidencia, exist_ok=True)
        evidencia = {
            "id": "EXP-ACUMULACION-%s" % marca, "fecha": _ahora(),
            "hipotesis": ("Partiendo del registro persistente, los ciclos mejoran o se "
                          "detienen por convergencia; la novedad estructural se registra "
                          "sin usarse para seleccionar."),
            "diseno": {"familias": list(FAMILIAS_ACTIVAS), "semilla": semilla,
                       "max_rechazos": MAX_RECHAZOS, "max_ciclos": MAX_CICLOS,
                       "criterio": "dev estricto y reservado no peor"},
            "antes": {"capacidades": antes},
            "despues": {"capacidades": len(registro["capacidades"])},
            "resumen": resumen,
            "mejor_actual": registro["mejor_actual"],
        }
        with open(os.path.join(salida_evidencia, "resultado.json"), "w",
                  encoding="utf-8") as handle:
            json.dump(evidencia, handle, indent=2, ensure_ascii=False)
        print("evidencia: %s" % salida_evidencia, flush=True)

    for familia, datos in resumen.items():
        print("%-10s convergida=%s aceptadas=%d rechazadas=%d dev=%s->%s "
              "reservado=%s nuevos=%s novedad=%s" % (
                  familia, datos["convergida"], datos["aceptadas"], datos["rechazadas"],
                  datos["dev_inicial"], datos["dev_final"], datos["reservado_final"],
                  datos["nuevos_final"], datos["novedad_max"]), flush=True)
    return registro, resumen


def main(argv=None):
    parser = argparse.ArgumentParser(description="Acumulacion con convergencia")
    parser.add_argument("--registro", default=None)
    parser.add_argument("--salida", default=os.path.join(".runs", "capacidades",
                                                         "registro.json"))
    parser.add_argument("--evidencia", default=DIR)
    parser.add_argument("--semilla", type=int, default=2026)
    args = parser.parse_args(argv)
    registro, _ = ejecutar(args.registro, args.evidencia, args.semilla)
    guardar(registro, args.salida)
    print("registro guardado: %s" % args.salida, flush=True)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
