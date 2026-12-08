"""Persistencia atómica tolerante a bloqueos de sincronización (MICELIO v4).

Motivo del cambio (defecto encontrado en ejecución real): el proyecto vive
dentro de una carpeta sincronizada por OneDrive. En Windows, ``os.replace``
sobre un archivo que el sincronizador tiene abierto falla con ``WinError 5``
(``PermissionError``). En la v3 eso convertía una escritura correcta en un
fallo aleatorio del ciclo evolutivo, sin diagnóstico.

Solución: reintentos con espera creciente sobre ``os.replace`` y limpieza
garantizada del temporal. Es la primitiva única que usan el linaje, la
comunicación y los recursos, en lugar de tres copias divergentes.
"""

import json
import os
import tempfile
import time

RETRIES = int(os.getenv("MICELIO_WRITE_RETRIES", "25"))
BASE_DELAY = float(os.getenv("MICELIO_WRITE_DELAY", "0.08"))


def replace_with_retry(src, dst, retries=None, base_delay=None):
    """Reemplaza ``src`` por ``dst`` reintentando si el archivo está bloqueado."""
    attempts = RETRIES if retries is None else int(retries)
    delay = BASE_DELAY if base_delay is None else float(base_delay)
    last_error = None
    for attempt in range(attempts):
        try:
            os.replace(src, dst)
            return True
        except (PermissionError, OSError) as error:  # WinError 5 / 32
            last_error = error
            time.sleep(min(2.0, delay * (attempt + 1)))
    # Último recurso: dejar el contenido en un respaldo al lado del destino.
    try:
        respaldo = dst + ".fallback"
        if os.path.exists(src):
            if os.path.exists(respaldo):
                os.unlink(respaldo)
            os.replace(src, respaldo)
    except OSError:
        pass
    raise last_error if last_error else OSError("no se pudo reemplazar %s" % dst)


def atomic_write_text(path, text):
    """Escribe texto de forma atómica con reintentos."""
    directory = os.path.dirname(path) or "."
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=directory, prefix=".micelio-", suffix=".tmp", text=True)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        replace_with_retry(tmp, path)
    finally:
        if os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass


def atomic_write_json(path, data, indent=2):
    """Escribe un JSON de forma atómica y legible."""
    payload = json.dumps(data, indent=indent, ensure_ascii=False) + "\n"
    atomic_write_text(path, payload)


def read_json(path, default=None):
    """Lee JSON; devuelve ``default`` si no existe. No oculta errores de formato."""
    if not os.path.exists(path):
        return default
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)
