"""Comunicación entre colonias: tablero compartido (estigmergia) y buzones.

Las colonias no dependen de un coordinador central: publican ofertas y resultados
en un tablero común, y se dejan mensajes en buzones propios. El tablero es la
memoria del entorno que otras colonias pueden aprovechar.
"""

import json
import os
import time

MAX_PUBLICACIONES = 500


class Tablero:
    """Tablero compartido de capacidades, ofertas y resultados."""

    def __init__(self, ruta):
        self.ruta = ruta
        self._datos = self._leer()

    def _leer(self):
        try:
            with open(self.ruta, "r", encoding="utf-8") as handle:
                return json.load(handle)
        except (OSError, json.JSONDecodeError):
            return {"publicaciones": []}

    def _guardar(self):
        os.makedirs(os.path.dirname(self.ruta) or ".", exist_ok=True)
        temporal = self.ruta + ".tmp"
        with open(temporal, "w", encoding="utf-8") as handle:
            json.dump(self._datos, handle, indent=2, ensure_ascii=False)
        os.replace(temporal, self.ruta)

    def publicar(self, tipo, datos):
        publicaciones = self._datos.setdefault("publicaciones", [])
        registro = {"cuando": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "tipo": tipo, "datos": datos}
        publicaciones.append(registro)
        # El tablero es memoria de trabajo reciente, no el archivo histórico.
        # Cada publicación se conserva en un journal append-only independiente;
        # el snapshot JSON solo mantiene una ventana para búsquedas rápidas.
        if len(publicaciones) > MAX_PUBLICACIONES:
            self._datos["publicaciones"] = publicaciones[-MAX_PUBLICACIONES:]
        journal = self.ruta + ".jsonl"
        os.makedirs(os.path.dirname(journal) or ".", exist_ok=True)
        with open(journal, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(registro, ensure_ascii=False) + "\\n")
        self._guardar()
        return registro

    def buscar(self, consulta, limite=20):
        terminos = [t for t in (consulta or "").lower().split() if t]
        salida = []
        for publicacion in reversed(self._datos.get("publicaciones", [])):
            texto = json.dumps(publicacion.get("datos"), ensure_ascii=False).lower()
            if any(t in texto for t in terminos):
                salida.append(publicacion)
            if len(salida) >= limite:
                break
        return salida

    def todo(self, limite=100):
        return self._datos.get("publicaciones", [])[-limite:]


class Buzon:
    """Buzón directo de una colonia (mensajes persistentes en disco)."""

    def __init__(self, directorio):
        self.directorio = directorio
        os.makedirs(self.directorio, exist_ok=True)

    def enviar(self, destino, remitente, asunto, cuerpo):
        nombre = "%s-%d.json" % (time.strftime("%Y%m%dT%H%M%S", time.gmtime()),
                                len(os.listdir(self.directorio)))
        ruta = os.path.join(self.directorio, nombre)
        with open(ruta, "w", encoding="utf-8") as handle:
            json.dump({"de": remitente, "asunto": asunto, "cuerpo": cuerpo,
                       "cuando": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())},
                      handle, indent=2, ensure_ascii=False)
        return ruta

    def recibir(self):
        salida = []
        for nombre in sorted(os.listdir(self.directorio)):
            ruta = os.path.join(self.directorio, nombre)
            try:
                with open(ruta, "r", encoding="utf-8") as handle:
                    salida.append(json.load(handle))
                os.unlink(ruta)
            except (OSError, json.JSONDecodeError):
                continue
        return salida
