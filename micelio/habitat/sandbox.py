"""Sandbox de ejecución de herramientas del ecosistema MICELIO.

Frontera real: cada artefacto se ejecuta en un **proceso separado** con:

- Python aislado (``-I -S``, sin PYTHONPATH ni site-packages),
- imports whitelisteados (nada de socket, subprocess, ctypes, os.system...),
- un *audit hook* que bloquea red, subprocesos y escritura fuera del directorio
  de ejecución,
- tiempo máximo por ejecución,
- entrada/salida por archivos JSON (nada de compartir memoria).

No es un sandbox del sistema operativo: es una frontera de proceso con permisos
mínimos, suficiente para ejecutar artefactos entre colonias y detectar código que
intenta salir. Las limitaciones se declaran en el manifiesto del hábitat.
"""

import json
import os
import subprocess
import sys
import time
import uuid

DIR = os.path.join(".runs", "sandbox")
MODULOS_PERMITIDOS = {
    "json", "re", "math", "datetime", "collections", "itertools", "functools",
    "statistics", "string", "decimal", "fractions", "heapq", "bisect",
    "unicodedata", "textwrap",
}

RUNNER = r'''
import json, os, sys

ENTRADA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "entrada.json")
SALIDA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "salida.json")
PERMITIDOS = %(permitidos)r

def _escribir(datos):
    with open(SALIDA, "w", encoding="utf-8") as handle:
        json.dump(datos, handle, ensure_ascii=False)

def _audit(evento, args):
    if evento.startswith("socket.") or evento.startswith("subprocess."):
        raise PermissionError("sandbox: bloqueado %%s" %% evento)
    if evento in ("os.system", "os.exec", "os.spawn", "os.fork", "os.posix_spawn"):
        raise PermissionError("sandbox: bloqueado %%s" %% evento)
    if evento == "open":
        ruta, modo = args[0], args[1]
        if modo and any(c in str(modo) for c in "wax+"):
            if os.path.abspath(str(ruta)) != os.path.abspath(SALIDA):
                raise PermissionError("sandbox: escritura bloqueada")

sys.addaudithook(_audit)

def _importar(nombre, *args, **kwargs):
    raiz = nombre.split(".")[0]
    if raiz not in PERMITIDOS:
        raise ImportError("sandbox: modulo no permitido: %%s" %% nombre)
    return __import__(nombre, *args, **kwargs)

SEGUROS = {
    "abs": abs, "all": all, "any": any, "bool": bool, "dict": dict, "divmod": divmod,
    "enumerate": enumerate, "filter": filter, "float": float, "format": format,
    "frozenset": frozenset, "int": int, "isinstance": isinstance, "iter": iter,
    "len": len, "list": list, "map": map, "max": max, "min": min, "next": next,
    "range": range, "reversed": reversed, "round": round, "set": set, "slice": slice,
    "sorted": sorted, "str": str, "sum": sum, "tuple": tuple, "zip": zip,
    "True": True, "False": False, "None": None, "__import__": _importar,
    "Exception": Exception, "ValueError": ValueError, "TypeError": TypeError,
    "KeyError": KeyError, "IndexError": IndexError, "print": lambda *a, **k: None,
}

def main():
    with open(ENTRADA, "r", encoding="utf-8") as handle:
        entrada = json.load(handle)
    ruta = os.path.join(os.path.dirname(os.path.abspath(__file__)), "programa.py")
    with open(ruta, "r", encoding="utf-8") as handle:
        codigo = handle.read()
    espacio = {"__builtins__": SEGUROS, "__name__": "capacidad"}
    try:
        exec(compile(codigo, "programa.py", "exec"), espacio)
        funcion = espacio.get("main")
        if not callable(funcion):
            raise ValueError("el programa no define main(entrada)")
        resultado = funcion(entrada)
        _escribir({"ok": True, "salida": resultado})
    except Exception as error:
        _escribir({"ok": False, "error": "%%s: %%s" %% (type(error).__name__, error)})
    return 0

raise SystemExit(main())
'''


class Resultado:
    def __init__(self, ok, salida=None, error=None, duracion_ms=0):
        self.ok = ok
        self.salida = salida
        self.error = error
        self.duracion_ms = duracion_ms

    def a_json(self):
        return {"ok": self.ok, "salida": self.salida, "error": self.error,
                "duracion_ms": self.duracion_ms}


def ejecutar(codigo, entrada, timeout=5.0, raiz=DIR):
    """Ejecuta un artefacto en un proceso aislado y devuelve el resultado."""
    trabajo = os.path.join(raiz, "ej_%s" % uuid.uuid4().hex[:12])
    os.makedirs(trabajo, exist_ok=True)
    with open(os.path.join(trabajo, "programa.py"), "w", encoding="utf-8") as handle:
        handle.write(codigo)
    with open(os.path.join(trabajo, "entrada.json"), "w", encoding="utf-8") as handle:
        json.dump(entrada, handle, ensure_ascii=False)
    with open(os.path.join(trabajo, "runner.py"), "w", encoding="utf-8") as handle:
        handle.write(RUNNER % {"permitidos": sorted(MODULOS_PERMITIDOS)})

    entorno = {
        "PYTHONPATH": "",
        "PYTHONNOUSERSITE": "1",
        "PYTHONHASHSEED": "0",
        "MICELIO_SANDBOX": "1",
        "PATH": os.environ.get("PATH", ""),
        "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
        "TEMP": trabajo,
    }
    inicio = time.time()
    try:
        subprocess.run([sys.executable, "-I", "-S", "runner.py"],
                       cwd=trabajo, env=entorno, timeout=timeout,
                       capture_output=True, text=True)
    except subprocess.TimeoutExpired:
        return Resultado(False, error="tiempo agotado (%ss)" % timeout,
                         duracion_ms=int((time.time() - inicio) * 1000))
    duracion = int((time.time() - inicio) * 1000)
    ruta = os.path.join(trabajo, "salida.json")
    if not os.path.exists(ruta):
        return Resultado(False, error="el proceso no produjo salida", duracion_ms=duracion)
    try:
        with open(ruta, "r", encoding="utf-8") as handle:
            datos = json.load(handle)
    except (OSError, json.JSONDecodeError) as error:
        return Resultado(False, error="salida ilegible: %s" % error, duracion_ms=duracion)
    if not datos.get("ok"):
        return Resultado(False, error=datos.get("error") or "fallo sin detalle",
                         duracion_ms=duracion)
    return Resultado(True, salida=datos.get("salida"), duracion_ms=duracion)


def verificar_aislamiento(raiz=DIR):
    """Comprueba de verdad que el sandbox bloquea red, subprocesos y escritura."""
    pruebas = {
        "red": "def main(e):\n    import socket\n    return socket.gethostname()",
        "subproceso": "def main(e):\n    import subprocess\n    return subprocess.run(['echo','x'])",
        "escritura": "def main(e):\n    open('fuera.txt','w').write('x')\n    return 1",
        "import_os": "def main(e):\n    import os\n    return os.getcwd()",
        "ok": "def main(e):\n    return {'v': e.get('x', 0) + 1}",
    }
    salida = {}
    for nombre, codigo in pruebas.items():
        resultado = ejecutar(codigo, {"x": 1}, raiz=raiz)
        salida[nombre] = {"ok": resultado.ok, "error": resultado.error}
    salida["aislado"] = (not salida["red"]["ok"] and not salida["subproceso"]["ok"]
                         and not salida["escritura"]["ok"] and not salida["import_os"]["ok"]
                         and salida["ok"]["ok"])
    return salida
