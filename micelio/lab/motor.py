"""Motor de experimentos: lotes, checkpoints, reanudacion e idempotencia."""

import json
import os
import time

from .evidencia import Evidencia


class Motor:
    def __init__(self, raiz, experimento_id, config, comando):
        self.raiz = raiz
        self.id = experimento_id
        self.config = config
        self.comando = comando
        self.evidencia = Evidencia(raiz, experimento_id)
        os.makedirs(raiz, exist_ok=True)
        self.ruta = os.path.join(raiz, experimento_id, "resultados.jsonl")
        self.evidencia.manifiesto(config, config.get("semillas", []), comando)

    def completadas(self):
        hechas = set()
        if os.path.exists(self.ruta):
            with open(self.ruta, "r", encoding="utf-8") as fh:
                for linea in fh:
                    linea = linea.strip()
                    if linea:
                        datos = json.loads(linea)
                        if datos.get("estado") == "ok":
                            hechas.add(datos["id"])
        return hechas

    def ejecutar(self, tareas, limite_segundos=None, max_tareas=None):
        """Solo los resultados 'ok' cuentan como completados; los fallos se reintentan."""
        """tareas: dict id -> funcion(). Devuelve resumen y nunca duplica ids."""
        hechas = self.completadas()
        inicio = time.time()
        ejecutadas = saltadas = 0
        motivo = "completado"
        for tarea_id, funcion in tareas.items():
            if tarea_id in hechas:
                saltadas += 1
                continue
            if limite_segundos and time.time() - inicio > limite_segundos:
                motivo = "presupuesto_agotado"
                break
            if max_tareas and ejecutadas >= max_tareas:
                motivo = "max_tareas"
                break
            try:
                resultado = funcion()
                estado = "ok"
            except Exception as error:  # noqa: BLE001
                resultado = {"error": "%s: %s" % (type(error).__name__, error)}
                estado = "fallo"
            with open(self.ruta, "a", encoding="utf-8") as fh:
                fh.write(json.dumps({"id": tarea_id, "estado": estado,
                                     "resultado": resultado,
                                     "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ",
                                                         time.gmtime())},
                                    ensure_ascii=False, sort_keys=True) + "\n")
            ejecutadas += 1
        fallidas = 0
        if os.path.exists(self.ruta):
            with open(self.ruta, "r", encoding="utf-8") as fh:
                ultimo = {}
                for linea in fh:
                    datos = json.loads(linea)
                    ultimo[datos["id"]] = datos.get("estado")
                fallidas = sum(1 for e in ultimo.values() if e == "fallo")
        pendientes = len(tareas) - len(hechas) - ejecutadas
        resumen = {"experimento": self.id, "tareas": len(tareas),
                   "ejecutadas": ejecutadas, "saltadas": saltadas,
                   "pendientes": max(0, pendientes), "fallidas": fallidas,
                   "estado_global": ("incompleto" if (fallidas or max(0, pendientes))
                                     else "completo"), "motivo": motivo,
                   "segundos": round(time.time() - inicio, 2)}
        self.evidencia.evento("lote", resumen)
        self.evidencia.guardar("resumen_lote.json", resumen)
        return resumen
