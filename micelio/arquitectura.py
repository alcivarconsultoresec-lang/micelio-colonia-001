"""Autoobservación de la arquitectura de MICELIO (v4.2).

El sistema examina su propio código con ``ast`` (sin ejecutarlo) y produce un
diagnóstico con evidencia: módulos, funciones, grafo de importaciones, módulos
huérfanos, duplicación de nombres y tamaño. De ese diagnóstico salen las
hipótesis de mejora que el bucle autorrecursivo intenta validar.

Nada de esto modifica el código fuente: las "variantes arquitectónicas" son
cambios en **mecanismos del motor** (selección, elitismo, cruce, presión,
mutación, diversidad), que se ejecutan aisladas y se comparan contra la versión
estable con un conjunto holdout. Solo se conservan las que mejoran.
"""

import ast
import os

EXCLUIR_DIRS = {".git", "__pycache__", ".runs", ".test-tmp", ".tmp", ".data", "node_modules"}
MODULOS_ENTRADA = {"__main__", "cli", "providers", "openrouter"}


# --------------------------------------------------------------------------
# Observación
# --------------------------------------------------------------------------
def listar_modulos(repo_dir):
    paquete = os.path.join(repo_dir, "micelio")
    if not os.path.isdir(paquete):
        return []
    modulos = []
    for nombre in sorted(os.listdir(paquete)):
        if not nombre.endswith(".py") or nombre.startswith("."):
            continue
        ruta = os.path.join(paquete, nombre)
        modulos.append({"nombre": nombre[:-3], "ruta": ruta, "bytes": os.path.getsize(ruta)})
    return modulos


def _parse(ruta):
    with open(ruta, "r", encoding="utf-8", errors="replace") as handle:
        fuente = handle.read()
    return fuente, ast.parse(fuente.lstrip('u{FEFF}'))


def inventario(repo_dir):
    informe = []
    for modulo in listar_modulos(repo_dir):
        fuente = None
        try:
            fuente, arbol = _parse(modulo["ruta"])
        except SyntaxError as error:
            informe.append({"modulo": modulo["nombre"], "error_sintaxis": str(error)})
            continue
        funciones = []
        clases = []
        importados = set()
        for nodo in ast.walk(arbol):
            if isinstance(nodo, (ast.FunctionDef, ast.AsyncFunctionDef)):
                funciones.append(nodo.name)
            elif isinstance(nodo, ast.ClassDef):
                clases.append(nodo.name)
            elif isinstance(nodo, ast.Import):
                for alias in nodo.names:
                    importados.add(alias.name.split(".")[0])
            elif isinstance(nodo, ast.ImportFrom):
                if nodo.level and nodo.module:
                    importados.add(nodo.module.split(".")[0])
                elif nodo.module:
                    importados.add(nodo.module.split(".")[0])
        informe.append({
            "modulo": modulo["nombre"],
            "lineas": fuente.count("\n") + 1,
            "bytes": modulo["bytes"],
            "funciones": funciones,
            "clases": clases,
            "importa": sorted(importados),
        })
    return informe


def grafo_imports(inventario_modulos):
    nombres = {item["modulo"] for item in inventario_modulos if "modulo" in item}
    grafo = {}
    for item in inventario_modulos:
        if "modulo" not in item:
            continue
        destinos = {nombre for nombre in item.get("importa", []) if nombre in nombres}
        grafo[item["modulo"]] = destinos
    return grafo


def modulos_huerfanos(inventario_modulos, grafo):
    importados = set()
    for destinos in grafo.values():
        importados.update(destinos)
    huerfanos = []
    for item in inventario_modulos:
        nombre = item.get("modulo")
        if not nombre or nombre in MODULOS_ENTRADA or nombre == "__init__":
            continue
        if nombre not in importados:
            huerfanos.append(nombre)
    return sorted(huerfanos)


def duplicados(inventario_modulos):
    vistos = {}
    for item in inventario_modulos:
        for funcion in item.get("funciones", []):
            vistos.setdefault(funcion, []).append(item["modulo"])
    return {nombre: modulos for nombre, modulos in vistos.items()
            if len(modulos) > 1 and nombre not in ("main", "run", "evaluate", "generate")}


def diagnosticar(repo_dir):
    """Diagnóstico con severidad y evidencia (no modifica nada)."""
    inventario_modulos = inventario(repo_dir)
    grafo = grafo_imports(inventario_modulos)
    huerfanos = modulos_huerfanos(inventario_modulos, grafo)
    repetidos = duplicados(inventario_modulos)
    total_lineas = sum(item.get("lineas", 0) for item in inventario_modulos)
    grandes = [item for item in inventario_modulos if item.get("lineas", 0) > 400]

    hallazgos = []
    for nombre in huerfanos:
        hallazgos.append({
            "id": "ARQ-ORFANDAD",
            "severidad": "MEDIO",
            "hallazgo": "módulo que nadie importa: %s" % nombre,
            "evidencia": "grafo de imports sin aristas entrantes",
            "accion": "conectar desde el motor o retirar si es código muerto",
        })
    for nombre, modulos in sorted(repetidos.items()):
        hallazgos.append({
            "id": "ARQ-DUPLICADO",
            "severidad": "BAJO",
            "hallazgo": "función %s repetida en %s" % (nombre, ", ".join(modulos)),
            "evidencia": "mismo nombre en varios módulos",
            "accion": "unificar en persistence/utilidades",
        })
    for item in grandes:
        hallazgos.append({
            "id": "ARQ-DIOS",
            "severidad": "MEDIO",
            "hallazgo": "módulo grande: %s (%d líneas)" % (item["modulo"], item["lineas"]),
            "evidencia": "tamaño superior a 400 líneas",
            "accion": "extraer submódulos con responsabilidad única",
        })
    if not hallazgos:
        hallazgos.append({
            "id": "ARQ-OK",
            "severidad": "INFO",
            "hallazgo": "sin defectos estructurales detectados",
            "evidencia": "grafo y tamaños dentro de rango",
            "accion": "continuar",
        })
    return {
        "modulos": len(inventario_modulos),
        "lineas_totales": total_lineas,
        "aristas": sum(len(destinos) for destinos in grafo.values()),
        "huerfanos": huerfanos,
        "duplicados": repetidos,
        "hallazgos": hallazgos,
    }


# --------------------------------------------------------------------------
# Catálogo de mecanismos mutables (variantes arquitectónicas)
# --------------------------------------------------------------------------
MECANISMOS = {
    "seleccion": ("elitista", "torneo", "diversidad"),
    "elitismo": (1, 2, 3, 4),
    "cruce": (True, False),
    "mutacion_base": (0.05, 0.10, 0.18, 0.28),
    "bonus_diversidad": (0.0, 0.05, 0.12),
    "presion": (0.0, 0.1, 0.2, 0.35),
}

CONFIG_BASE = {
    "seleccion": "elitista",
    "elitismo": 2,
    "cruce": False,
    "mutacion_base": 0.10,
    "bonus_diversidad": 0.0,
    "presion": 0.1,
}


def config_normalizada(config):
    base = dict(CONFIG_BASE)
    for clave, valores in MECANISMOS.items():
        valor = (config or {}).get(clave)
        if valor in valores:
            base[clave] = valor
    return base


def clave_config(config):
    normalizada = config_normalizada(config)
    return "|".join("%s=%s" % (clave, normalizada[clave]) for clave in sorted(normalizada))


def generar_variantes(actual, rng, cantidad=3):
    """Propone variantes cambiando uno o dos mecanismos respecto de ``actual``."""
    variantes = []
    usados = set()
    intentos = 0
    while len(variantes) < cantidad and intentos < 40:
        intentos += 1
        candidata = config_normalizada(actual)
        claves = rng.sample(sorted(MECANISMOS), 2 if rng.random() < 0.35 else 1)
        for clave in claves:
            opciones = [valor for valor in MECANISMOS[clave] if valor != candidata[clave]]
            candidata[clave] = rng.choice(opciones)
        marca = clave_config(candidata)
        if marca in usados or marca == clave_config(actual):
            continue
        usados.add(marca)
        variantes.append(candidata)
    return variantes
