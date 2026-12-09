"""Acumulación entre corridas: registro versionado de capacidades.

Cada ejecución:

1. lee el registro persistente (rama `estado` en CI, archivo local en pruebas),
2. parte de la mejor capacidad registrada de la familia,
3. intenta mejorarla con mutaciones medidas y con **recombinación** de otra
   capacidad de la misma familia,
4. solo acepta el cambio si mejora en desarrollo **y no empeora** el reservado
   (la aceptación no puede sobreajustar el conjunto que se evalúa),
5. publica la nueva versión con su padre y su historial.

Sin esto, cada corrida repite experimentos y no hay inteligencia acumulativa: solo
actividad. Con esto, el registro crece con evidencia y el sistema puede demostrar
qué sabe ahora que no sabía en la corrida anterior.
"""

import argparse
import json
import os
import random
import time

from . import evolucion_familias as ef

DIR = os.path.join("experimentos", "habitat")
FAMILIA = "pedidos"
INTENTOS = 12
TOLERANCIA_RESERVADO = 0.0


def _ahora():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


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
    return {"version": 1, "familia": FAMILIA, "capacidades": [], "historial": []}


def guardar(registro, ruta):
    os.makedirs(os.path.dirname(ruta) or ".", exist_ok=True)
    temporal = ruta + ".tmp"
    with open(temporal, "w", encoding="utf-8") as handle:
        json.dump(registro, handle, indent=2, ensure_ascii=False)
    os.replace(temporal, ruta)
    return ruta


def _mejor_de(registro, familia):
    candidatas = [c for c in registro["capacidades"] if c.get("familia") == familia]
    if not candidatas:
        return None
    return max(candidatas, key=lambda c: (c.get("dev") or 0.0, c.get("version") or 0))


def _mejorar(mejor, rng):
    """Intenta mejorar una capacidad por mutación medida; devuelve la mejor propuesta."""
    codigo = mejor["codigo"]
    dev = ef.puntuar(codigo, ef.FAMILIAS[FAMILIA]["desarrollo"])
    propuesta = {"codigo": codigo, "dev": dev, "operador": "base",
                 "genes": sorted(ef.genes_presentes(codigo))}
    for _ in range(INTENTOS):
        mutacion = ef.mutar(codigo, FAMILIA, rng)
        if mutacion is None:
            continue
        candidato_dev = ef.puntuar(mutacion["codigo"], ef.FAMILIAS[FAMILIA]["desarrollo"])
        if candidato_dev > propuesta["dev"]:
            propuesta = {"codigo": mutacion["codigo"], "dev": candidato_dev,
                         "operador": mutacion["operador"],
                         "genes": mutacion["genes"]}
    return propuesta


def _recombinar(registro, mejor):
    """Cruza la mejor capacidad con otra versión anterior de la misma familia."""
    familiares = [c for c in registro["capacidades"] if c.get("familia") == FAMILIA]
    otras = [c for c in familiares if c.get("hash") != mejor.get("hash")]
    if not otras:
        return None
    segunda = max(otras, key=lambda c: c.get("dev") or 0.0)
    codigo = ef.FAMILIAS[FAMILIA]["base"]
    for clave in sorted(ef.genes_presentes(mejor["codigo"])
                        | ef.genes_presentes(segunda["codigo"])):
        codigo = ef.insertar(codigo, FAMILIA, clave)
    dev = ef.puntuar(codigo, ef.FAMILIAS[FAMILIA]["desarrollo"])
    return {"codigo": codigo, "dev": dev, "operador": "recombinar",
            "genes": sorted(ef.genes_presentes(codigo)), "padre2": segunda.get("id")}


def ejecutar(registro_ruta=None, evidencia_dir=None, semilla=2026):
    registro = cargar(registro_ruta)
    antes = len(registro["capacidades"])
    mejor = _mejor_de(registro, FAMILIA)
    if mejor is None:
        codigo = ef.FAMILIAS[FAMILIA]["base"]
        mejor = {"id": "cap-%s-v1" % FAMILIA, "familia": FAMILIA, "version": 1,
                 "codigo": codigo, "hash": "base",
                 "genes": sorted(ef.genes_presentes(codigo)),
                 "dev": ef.puntuar(codigo, ef.FAMILIAS[FAMILIA]["desarrollo"]),
                 "reservado": ef.puntuar(codigo, ef.FAMILIAS[FAMILIA]["reservado"]),
                 "padre": None, "creada": _ahora(), "operador": "base"}
        registro["capacidades"].append(mejor)
        registro["historial"].append({"cuando": _ahora(), "evento": "semilla",
                                      "capacidad": mejor["id"]})

    rng = random.Random(semilla)
    propuesta = _mejorar(mejor, rng)
    cruce = _recombinar(registro, mejor)
    if cruce and cruce["dev"] > propuesta["dev"]:
        propuesta = cruce

    reservado = ef.puntuar(propuesta["codigo"], ef.FAMILIAS[FAMILIA]["reservado"])
    reservado_actual = mejor.get("reservado", 0.0)
    aceptada = (propuesta["dev"] > (mejor.get("dev") or 0.0)
                and reservado >= reservado_actual - TOLERANCIA_RESERVADO)
    resultado = {"aceptada": False, "mejor_antes": mejor["id"],
                 "dev_antes": mejor.get("dev"), "reservado_antes": reservado_actual,
                 "propuesta_dev": propuesta["dev"], "propuesta_reservado": reservado,
                 "operador": propuesta["operador"]}
    if aceptada:
        version = max(c.get("version") or 0 for c in registro["capacidades"]) + 1
        nueva = {
            "id": "cap-%s-v%d" % (FAMILIA, version), "familia": FAMILIA,
            "version": version, "codigo": propuesta["codigo"],
            "hash": __import__("hashlib").sha256(
                propuesta["codigo"].encode("utf-8")).hexdigest(),
            "genes": propuesta["genes"], "dev": propuesta["dev"],
            "reservado": reservado, "padre": mejor["id"],
            "padre2": propuesta.get("padre2"), "operador": propuesta["operador"],
            "creada": _ahora(),
        }
        registro["capacidades"].append(nueva)
        registro["historial"].append({"cuando": _ahora(), "evento": "mejora",
                                      "capacidad": nueva["id"],
                                      "desde": mejor["id"],
                                      "operador": propuesta["operador"]})
        mejor = nueva
        resultado["aceptada"] = True
        resultado["mejor_despues"] = nueva["id"]
    else:
        registro["historial"].append({"cuando": _ahora(), "evento": "rechazo",
                                      "propuesta_dev": propuesta["dev"],
                                      "propuesta_reservado": reservado,
                                      "motivo": "no mejora en desarrollo o empeora reservado"})

    nuevo_reservado = ef.puntuar(mejor["codigo"], ef.FAMILIAS[FAMILIA]["reservado"])
    nuevos = ef.puntuar(mejor["codigo"], ef.FAMILIAS[FAMILIA]["nuevos"])
    registro["ultima_ejecucion"] = _ahora()
    registro["mejor_actual"] = {"id": mejor["id"], "dev": mejor.get("dev"),
                                "reservado": nuevo_reservado, "nuevos": nuevos,
                                "genes": mejor.get("genes")}

    salida_evidencia = None
    if evidencia_dir:
        marca = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
        salida_evidencia = os.path.join(evidencia_dir, "EXP-ACUMULACION-%s" % marca)
        os.makedirs(salida_evidencia, exist_ok=True)
        registro_completo = {
            "id": "EXP-ACUMULACION-%s" % marca,
            "fecha": _ahora(),
            "hipotesis": ("Partiendo del registro persistente, una nueva corrida puede "
                          "mejorar la capacidad sin empeorar el reservado, y el registro "
                          "acumula versiones con evidencia."),
            "antes": {"capacidades": antes},
            "despues": {"capacidades": len(registro["capacidades"])},
            "resultado": resultado,
            "mejor_actual": registro["mejor_actual"],
            "registro": {"ruta": registro_ruta, "version": registro["version"]},
        }
        with open(os.path.join(salida_evidencia, "resultado.json"), "w",
                  encoding="utf-8") as handle:
            json.dump(registro_completo, handle, indent=2, ensure_ascii=False)
        print("evidencia: %s" % salida_evidencia, flush=True)

    print("acumulacion: %s · antes=%d despues=%d · dev %.3f->%s · reservado %s->%.3f "
          "nuevos=%.3f" % (
              "ACEPTADA" if resultado["aceptada"] else "RECHAZADA", antes,
              len(registro["capacidades"]), mejor.get("dev") or 0.0,
              "%.3f" % resultado["propuesta_dev"], resultado["reservado_antes"],
              nuevo_reservado, nuevos), flush=True)
    return registro, resultado


def main(argv=None):
    parser = argparse.ArgumentParser(description="Acumulacion de capacidades")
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
