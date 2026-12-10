"""Evidencia reproducible: manifiesto, hashes y estado de publicacion."""

import hashlib
import json
import os
import subprocess
import time


def sha256_texto(texto):
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def sha256_archivo(ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as fh:
        for bloque in iter(lambda: fh.read(65536), b""):
            h.update(bloque)
    return h.hexdigest()


def version_codigo():
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    except Exception:  # noqa: BLE001
        return "desconocida"


class Evidencia:
    def __init__(self, raiz, experimento_id):
        self.raiz = os.path.join(raiz, experimento_id)
        os.makedirs(self.raiz, exist_ok=True)
        self.id = experimento_id
        self.eventos = []

    def evento(self, tipo, datos):
        registro = {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "tipo": tipo, "datos": datos}
        self.eventos.append(registro)
        with open(os.path.join(self.raiz, "eventos.jsonl"), "a", encoding="utf-8") as fh:
            fh.write(json.dumps(registro, ensure_ascii=False, sort_keys=True) + "\n")

    def guardar(self, nombre, datos):
        ruta = os.path.join(self.raiz, nombre)
        with open(ruta, "w", encoding="utf-8") as fh:
            json.dump(datos, fh, indent=2, ensure_ascii=False, sort_keys=True)
        return {"archivo": nombre, "sha256": sha256_archivo(ruta)}

    def manifiesto(self, config, semillas, comando):
        import glob, platform
        try:
            rama = subprocess.check_output(["git", "rev-parse", "--abbrev-ref", "HEAD"],
                                           text=True).strip()
            dirty = bool(subprocess.check_output(["git", "status", "--porcelain"],
                                                 text=True).strip())
        except Exception:  # noqa: BLE001
            rama, dirty = "desconocida", True
        codigo = {}
        for ruta in sorted(glob.glob("micelio/lab/*.py") + glob.glob("micelio/game001/*.py")):
            codigo[ruta] = sha256_archivo(ruta)
        datos = {"experimento": self.id, "version_codigo": version_codigo(),
                 "rama": rama, "dirty": dirty, "reproducible_desde_commit": not dirty,
                 "python": platform.python_version(), "hashes_codigo": codigo,
                 "fecha": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                 "config": config, "semillas": semillas,
                 "config_sha256": sha256_texto(json.dumps(config, sort_keys=True)),
                 "comando_reproduccion": comando}
        self.guardar("manifiesto.json", datos)
        return datos
