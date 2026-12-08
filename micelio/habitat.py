"""Descubrimiento del hábitat de MICELIO (v5, Objetivo 3).

Qué resuelve: la colonia no debe asumir dónde está corriendo. Este módulo
**mide** el entorno (no una lista estática de proveedores) y adapta la carga:

* capacidades del intérprete y del equipo (versión, CPU, memoria, disco);
* posibilidad real de escribir (lo comprueba escribiendo);
* alcance de red (intento TCP corto, no una promesa de configuración);
* proveedores de inteligencia efectivamente disponibles en este hábitat;
* presupuesto recomendado de generaciones y población según lo anterior;
* viabilidad: si el hábitat no sirve, lo dice y por qué.

``vigilar`` compara dos mediciones y detecta cuándo un entorno deja de ser
viable (por ejemplo, un runner efímero perdió red o disco), para que la colonia
pueda degradar en vez de fallar.

Todo es determinista y sin dependencias: solo biblioteca estándar.
"""

import os
import platform
import shutil
import socket
import sys
import time

VERSION = "1.0"


def _probar_escritura(base):
    try:
        os.makedirs(base, exist_ok=True)
        ruta = os.path.join(base, ".habitat-probe")
        with open(ruta, "w", encoding="utf-8") as handle:
            handle.write("ok")
        os.unlink(ruta)
        return True, "escritura verificada en %s" % base
    except Exception as error:  # noqa: BLE001
        return False, "sin escritura en %s: %s" % (base, error)


def _probar_red(host="github.com", puerto=443, timeout=1.5):
    try:
        with socket.create_connection((host, puerto), timeout=timeout):
            return True, "TCP %s:%s alcanzable" % (host, puerto)
    except OSError as error:
        return False, "TCP %s:%s no alcanzable: %s" % (host, puerto, error)


def _memoria_gb():
    try:
        if hasattr(os, "sysconf"):
            return round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1e9, 2)
    except (ValueError, OSError, AttributeError):
        pass
    return None


def detectar(base=".runs/habitat", probar_red=True, entorno=None):
    """Mide el hábitat actual y devuelve un informe serializable."""
    entorno = entorno or {}
    escritura_ok, escritura_motivo = _probar_escritura(base)
    if probar_red:
        red_ok, red_motivo = _probar_red()
    else:
        red_ok, red_motivo = False, "medición de red desactivada"

    cpus = entorno.get("cpus") or os.cpu_count() or 1
    memoria = entorno.get("memoria_gb", _memoria_gb())
    disco = None
    try:
        uso = shutil.disk_usage(base if os.path.isdir(base) else ".")
        disco = round(uso.free / 1e9, 2)
    except OSError:
        pass

    proveedores = []
    try:
        from .providers import probe_all

        proveedores = probe_all(allow_network=red_ok)
    except Exception as error:  # noqa: BLE001
        proveedores = [{"provider": "desconocido", "available": False, "reason": str(error)[:120]}]

    disponibles = [p["provider"] for p in proveedores if p.get("available")]

    # Presupuesto adaptado: sin red no se pueden pagar consultas externas y el
    # trabajo pasa a ser determinista; con pocos núcleos se reduce la población.
    poblacion = 12 if cpus >= 4 else 8 if cpus >= 2 else 4
    generaciones = 12 if cpus >= 4 else 8
    if not escritura_ok:
        generaciones = 0

    viable = escritura_ok and generaciones > 0
    motivos = []
    if not escritura_ok:
        motivos.append(escritura_motivo)
    if not red_ok:
        motivos.append("sin red: solo proveedor determinista")
    if not motivos:
        motivos.append("hábitat funcional")

    return {
        "version": VERSION,
        "medido_en": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "plataforma": platform.platform(),
        "python": platform.python_version(),
        "ejecutable": sys.executable,
        "cwd": os.getcwd(),
        "cpus": cpus,
        "memoria_gb": memoria,
        "disco_libre_gb": disco,
        "escritura": {"ok": escritura_ok, "motivo": escritura_motivo},
        "red": {"ok": red_ok, "motivo": red_motivo},
        "proveedores": proveedores,
        "proveedores_disponibles": disponibles,
        "presupuesto_recomendado": {"generaciones": generaciones, "poblacion": poblacion},
        "viable": viable,
        "motivos": motivos,
    }


def seleccionar(config, habitat):
    """Adapta una configuración al hábitat medido (no la fuerza)."""
    ajustada = dict(config)
    presupuesto = habitat.get("presupuesto_recomendado") or {}
    ajustada["poblacion"] = min(int(config.get("poblacion", 12)), int(presupuesto.get("poblacion", 12)) or 1)
    ajustada["generaciones"] = min(int(config.get("generaciones", 8)), int(presupuesto.get("generaciones", 8)))
    if not (habitat.get("red") or {}).get("ok"):
        ajustada["consultar"] = False
        ajustada["motivo_ajuste"] = "sin red: cognición externa desactivada"
    if not (habitat.get("escritura") or {}).get("ok"):
        ajustada["generaciones"] = 0
        ajustada["motivo_ajuste"] = "sin escritura: no se puede persistir estado"
    return ajustada


def vigilar(previo, actual):
    """Compara dos mediciones y decide si el hábitat sigue sirviendo."""
    cambios = []
    if previo.get("red", {}).get("ok") and not actual.get("red", {}).get("ok"):
        cambios.append("perdida de red")
    if previo.get("escritura", {}).get("ok") and not actual.get("escritura", {}).get("ok"):
        cambios.append("perdida de escritura")
    antes = set(previo.get("proveedores_disponibles") or [])
    ahora = set(actual.get("proveedores_disponibles") or [])
    if antes - ahora:
        cambios.append("proveedores perdidos: %s" % ", ".join(sorted(antes - ahora)))
    if ahora - antes:
        cambios.append("proveedores nuevos: %s" % ", ".join(sorted(ahora - antes)))
    return {
        "cambios": cambios,
        "sigue_viable": bool(actual.get("viable")),
        "degradado": bool(cambios) or not actual.get("viable"),
    }
