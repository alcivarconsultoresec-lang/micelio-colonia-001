"""Continuidad del estado entre ejecutores efímeros (v5, Objetivo 4).

Problema: un runner de GitHub Actions vive minutos y se destruye. Si MICELIO
guarda su estado solo en el disco local, cada ejecución empieza de cero.

Solución: un **paquete de continuidad** — un JSON autodescriptivo con el estado
de la colonia, su hash y la procedencia de la ejecución — que se puede:

* exportar al terminar (y subir como artefacto del workflow);
* importar al empezar (artefacto descargado o copia en el repositorio);
* verificar su integridad antes de reanudar;
* conservar un historial de paquetes para auditar la cadena de continuidad.

Nunca incluye claves ni credenciales: solo estado de simulación.
"""

import hashlib
import json
import os
import time

from .persistence import atomic_write_json, read_json

VERSION = "1.0"


def _hash(payload):
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def exportar(estado_path, destino_dir, *, origen="local", commit="", extra=None):
    """Empaqueta el estado de la colonia con su hash y procedencia."""
    estado = read_json(estado_path, None)
    if estado is None:
        return {"ok": False, "motivo": "no existe estado en %s" % estado_path}
    os.makedirs(destino_dir, exist_ok=True)
    paquete = {
        "version_paquete": VERSION,
        "exportado_en": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "origen": origen,
        "commit": commit,
        "generacion": estado.get("generacion"),
        "poblacion": len(estado.get("poblacion") or []),
        "hash_estado": _hash(estado),
        "estado": estado,
        "extra": extra or {},
    }
    destino = os.path.join(destino_dir, "micelio-continuidad.json")
    atomic_write_json(destino, paquete)
    return {
        "ok": True,
        "paquete": destino,
        "hash_estado": paquete["hash_estado"],
        "generacion": paquete["generacion"],
        "bytes": os.path.getsize(destino),
    }


def importar(origen, estado_path, *, exigir_hash=True):
    """Carga un paquete de continuidad y restaura el estado de la colonia."""
    paquete = read_json(origen, None)
    if paquete is None:
        return {"ok": False, "motivo": "paquete no encontrado: %s" % origen}
    if paquete.get("version_paquete") != VERSION:
        return {"ok": False, "motivo": "version de paquete no soportada: %s" % paquete.get("version_paquete")}
    estado = paquete.get("estado")
    if not isinstance(estado, dict):
        return {"ok": False, "motivo": "paquete sin estado valido"}
    if exigir_hash and _hash(estado) != paquete.get("hash_estado"):
        return {"ok": False, "motivo": "hash no coincide: paquete corrupto o modificado"}
    os.makedirs(os.path.dirname(estado_path) or ".", exist_ok=True)
    atomic_write_json(estado_path, estado)
    return {
        "ok": True,
        "generacion": estado.get("generacion"),
        "poblacion": len(estado.get("poblacion") or []),
        "origen": paquete.get("origen"),
        "exportado_en": paquete.get("exportado_en"),
    }


def reanudar(base=".runs/v5", nombre_estado="estado.json",
             candidatos=("micelio-continuidad.json", ".runs/v5/micelio-continuidad.json")):
    """Busca el paquete más reciente y restaura el estado. Devuelve qué hizo."""
    ruta_estado = os.path.join(base, nombre_estado)
    if os.path.exists(ruta_estado):
        estado = read_json(ruta_estado, {}) or {}
        return {"ok": True, "fuente": "estado local", "generacion": estado.get("generacion"),
                "accion": "continuar"}
    buscados = []
    for candidato in candidatos:
        for prefijo in ("", base):
            ruta = os.path.join(prefijo, candidato) if prefijo else candidato
            buscados.append(ruta)
            if os.path.exists(ruta):
                resultado = importar(ruta, ruta_estado)
                resultado["fuente"] = ruta
                return resultado
    return {"ok": False, "motivo": "sin estado ni paquete de continuidad", "buscados": buscados[:6]}


def historial(directorio="experimentos/nocturnos/continuidad"):
    """Lista los paquetes archivados, del más nuevo al más antiguo."""
    if not os.path.isdir(directorio):
        return []
    paquetes = []
    for nombre in sorted(os.listdir(directorio)):
        if not nombre.endswith(".json"):
            continue
        ruta = os.path.join(directorio, nombre)
        try:
            paquete = read_json(ruta, {}) or {}
        except Exception:  # noqa: BLE001
            continue
        paquetes.append({
            "archivo": nombre,
            "generacion": paquete.get("generacion"),
            "exportado_en": paquete.get("exportado_en"),
            "origen": paquete.get("origen"),
            "hash_estado": paquete.get("hash_estado"),
        })
    return sorted(paquetes, key=lambda item: item.get("exportado_en") or "", reverse=True)
