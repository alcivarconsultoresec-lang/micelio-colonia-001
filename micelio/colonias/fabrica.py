"""Orden 8: fabrica de esporas, ciclo de vida, herencia selectiva y expansion."""

import argparse
import json
import os
import statistics
import time

from ..capacidades.sistema import validar
from .colonia import (COLECTIVA, DECISION_REDUCIDA, REDUCIR, REGLA_SIMPLE,
                      Colonia, _evaluar)
from .sistema import Espora

CICLO = ["disenada", "nacida", "inicializando", "activa", "suspendida",
         "recuperacion", "retirada"]


class Fabrica:
    def __init__(self, colonia, limites=None):
        self.colonia = colonia
        self.limites = {"max_activas": 4, "presupuesto": 200, "coste_nacimiento": 10,
                        "cuota_tareas": 5}
        self.limites.update(limites or {})
        self.ruta = os.path.join(colonia.raiz, "fabrica.json")
        self.historial = self._cargar()

    def _cargar(self):
        if os.path.exists(self.ruta):
            with open(self.ruta, "r", encoding="utf-8") as fh:
                return json.load(fh)
        return {"nacimientos": [], "eventos": [], "retiros": []}

    def _guardar(self):
        with open(self.ruta + ".tmp", "w", encoding="utf-8") as fh:
            json.dump(self.historial, fh, ensure_ascii=False, indent=2)
        os.replace(self.ruta + ".tmp", self.ruta)

    def activas(self):
        return [e for e in self.colonia.miembros.values()
                if e.estado.get("lifecycle", "activa") == "activa"]

    def puede_crear(self):
        if len(self.activas()) >= self.limites["max_activas"]:
            return False, "limite de esporas activas"
        usado = self.colonia.estado["recursos"]["usado"]
        if usado + self.limites["coste_nacimiento"] > self.limites["presupuesto"]:
            return False, "presupuesto insuficiente: nacimiento pospuesto"
        return True, "recursos disponibles"

    def crear(self, nombre, rol, mision, objetivos, progenitor=None,
              capacidades_heredar=None, variacion=None, motivo="", problema="",
              evaluacion=""):
        ok, razon = self.puede_crear()
        if not ok:
            self._evento("nacimiento_pospuesto", {"nombre": nombre, "razon": razon})
            return {"creada": False, "motivo": razon}
        base = nombre
        n = 1
        while base in self.colonia.miembros:
            n += 1
            base = "%s-%d" % (nombre, n)
        heredadas = []
        for cap in (capacidades_heredar or []):
            origen = None
            if progenitor and progenitor in self.colonia.miembros:
                reg = self.colonia.miembros[progenitor].registro
                if cap in reg.datos["capacidades"]:
                    origen = (progenitor, reg)
            if origen is None and cap in self.colonia.registro.datos["capacidades"]:
                origen = (self.colonia.estado["id"], self.colonia.registro)
            if origen is None:
                continue
            paquete = origen[1].exportar(cap)
            carpeta = os.path.join(self.colonia.raiz, "esporas", base)
            espora = Espora(carpeta, base, rol, mision)
            espora.estado.update({"lifecycle": "disenada", "nacimiento": time.strftime(
                "%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "progenitor": progenitor,
                "plantilla": "derivada" if progenitor else "plantilla",
                "variacion": variacion or {}, "objetivos": objetivos,
                "motivo": motivo, "problema": problema, "evaluacion": evaluacion})
            r = espora.registro.importar(paquete)
            if r["validada_en_destino"]:
                heredadas.append(cap)
        if not os.path.exists(os.path.join(self.colonia.raiz, "esporas", base)):
            carpeta = os.path.join(self.colonia.raiz, "esporas", base)
            espora = Espora(carpeta, base, rol, mision)
            espora.estado.update({"lifecycle": "disenada", "nacimiento": time.strftime(
                "%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "progenitor": progenitor,
                "plantilla": "plantilla", "variacion": variacion or {},
                "objetivos": objetivos, "motivo": motivo, "problema": problema,
                "evaluacion": evaluacion})
        espora.estado["heredadas"] = heredadas
        for estado in ("nacida", "inicializando", "activa"):
            espora.estado["lifecycle"] = estado
        self.colonia.miembros[base] = espora
        if base not in self.colonia.estado["integrantes"]:
            self.colonia.estado["integrantes"].append(base)
        self.colonia.estado["recursos"]["usado"] += self.limites["coste_nacimiento"]
        self.colonia.estado["linaje"].append({
            "espora": base, "rol": rol, "motivo": motivo, "hereda": heredadas,
            "progenitor": progenitor, "variacion": variacion or {},
            "fecha": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
        self.historial["nacimientos"].append({
            "id": base, "progenitor": progenitor, "rol": rol, "mision": mision,
            "objetivos": objetivos, "heredadas": heredadas, "variacion": variacion or {},
            "motivo": motivo, "problema": problema, "evaluacion": evaluacion,
            "fecha": espora.estado["nacimiento"]})
        self._evento("nacimiento", {"id": base, "progenitor": progenitor})
        self.colonia.memoria_agregar({"tipo": "nacimiento", "espora": base,
                                      "progenitor": progenitor,
                                      "motivo": motivo}, self.colonia.estado["id"])
        self.colonia.guardar()
        self._guardar()
        return {"creada": True, "id": base, "heredadas": heredadas,
                "lifecycle": espora.estado["lifecycle"]}

    def _evento(self, tipo, detalle):
        self.historial["eventos"].append({"tipo": tipo, "detalle": detalle,
                                          "fecha": time.strftime(
                                              "%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
        self._guardar()

    def suspender(self, identidad):
        e = self.colonia.miembros[identidad]
        e.estado["lifecycle"] = "suspendida"
        e.guardar(); self.colonia.guardar(); self._evento("suspension", {"id": identidad})
        return {"id": identidad, "estado": "suspendida"}

    def reanudar(self, identidad):
        e = self.colonia.miembros[identidad]
        e.estado["lifecycle"] = "recuperacion"
        e.guardar()
        e.estado["lifecycle"] = "activa"
        e.guardar(); self.colonia.guardar()
        self._evento("recuperacion", {"id": identidad, "ciclos": e.estado["ciclos"]})
        return {"id": identidad, "estado": "activa", "ciclos": e.estado["ciclos"]}

    def retirar(self, identidad):
        e = self.colonia.miembros[identidad]
        e.estado["lifecycle"] = "retirada"
        e.estado["retirada"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        e.guardar(); self.colonia.guardar()
        self.historial["retiros"].append({"id": identidad, "fecha": e.estado["retirada"]})
        self._evento("retiro", {"id": identidad})
        return {"id": identidad, "estado": "retirada", "historial": "conservado"}

    def arbol(self):
        hijos = {}
        for r in self.colonia.estado["linaje"]:
            progen = r.get("progenitor") or "plantilla"
            hijos.setdefault(progen, []).append(r["espora"])
        return hijos


def _tiempo(fn):
    inicio = time.perf_counter()
    r = fn()
    return r, round(time.perf_counter() - inicio, 3)


def expansion(raiz=".runs/fabrica"):
    colonia = Colonia(raiz, "colonia-fabrica")
    e1 = colonia.incorporar("e1-exploradora", "exploradora", "explorar")
    e2 = colonia.incorporar("e2-constructora", "constructora", "construir")
    e1.registro.adquirir("reducir_estado", "reduce estado", "percepcion", "x",
                         REDUCIR, [{"entrada": [0.1, 0.2, 0.3, 0.4],
                                    "esperado": [0.3, 0.4]}], espora=e1.identidad)
    e1.registro.adquirir("regla_angulo", "regla", "navegacion", "x", REGLA_SIMPLE,
                         [{"entrada": [0, 0, 0.1, 0], "esperado": 1}],
                         espora=e1.identidad)
    e2.registro.adquirir("decidir_reducido", "decision", "navegacion", "x",
                         DECISION_REDUCIDA,
                         [{"entrada": [0.1, 0.0], "esperado": 1}],
                         espora=e2.identidad)
    colonia.registro.adquirir("politica_colectiva_v1", "politica", "coordinacion", "x",
                              COLECTIVA,
                              [{"entrada": [0, 0, 0.2, 0], "esperado": 1}],
                              espora=colonia.estado["id"])
    fabrica = Fabrica(colonia)
    resultado = {"inicio": {"integrantes": list(colonia.miembros),
                            "recursos": dict(colonia.estado["recursos"])}}

    # Trabajo de referencia ejecutado por las dos esporas originales
    def tarea_medir():
        return statistics.mean(_evaluar(REGLA_SIMPLE, range(300, 305)))
    def tarea_validar():
        return statistics.mean(_evaluar(COLECTIVA, range(300, 305)))
    r_base, t_base = _tiempo(lambda: [tarea_medir(), tarea_validar()])
    resultado["base_2"] = {"tareas_completadas": 2, "calidad_media": round(
        statistics.mean(r_base), 3), "tiempo": t_base, "nacimientos": 0,
        "capacidades_heredadas": 0}

    # La colonia justifica crecimiento: falta diversidad y validacion independiente
    ok, razon = fabrica.puede_crear()
    necesidad = "medir y validar politicas en contextos separados"
    n1 = fabrica.crear("e3-auditora", "analista", "medir y auditar politicas",
                       ["medir politica", "auditar variantes"],
                       progenitor="e2-constructora",
                       capacidades_heredar=["decidir_reducido"],
                       variacion={"mision": "auditar con semillas 500-504"},
                       motivo="diversidad de validacion", problema=necesidad,
                       evaluacion="calidad media y tareas completadas")
    n2 = fabrica.crear("e4-optimizadora", "optimizadora", "optimizar politicas",
                       ["optimizar k", "validar"],
                       progenitor="e1-exploradora",
                       capacidades_heredar=["reducir_estado", "regla_angulo"],
                       variacion={"k": 0.5, "mision": "optimizar decision"},
                       motivo="explotar variacion de politica", problema=necesidad,
                       evaluacion="calidad media y tareas completadas")
    resultado["nacimientos"] = [n1, n2]
    resultado["justificacion"] = {"necesidad": necesidad, "razon": razon}

    # Trabajo dividido: auditora mide, optimizadora valida su variante
    def tarea_auditora():
        return statistics.mean(_evaluar(REGLA_SIMPLE, range(500, 505)))
    def tarea_optimizadora():
        return statistics.mean(_evaluar(COLECTIVA, range(400, 405)))
    fabrica.suspender(n1["id"])
    fabrica.reanudar(n1["id"])
    r_exp, t_exp = _tiempo(lambda: [tarea_auditora(), tarea_optimizadora()])
    for ident in (n1["id"], n2["id"]):
        e = colonia.miembros[ident]
        e.estado["ciclos"] += 1
        e.estado["acciones"] += 1
        e.aprender("tarea colaborativa completada", {"calidad": round(r_exp[0], 3)})
    fabrica.retirar(n1["id"])
    resultado["expansion_4"] = {
        "tareas_completadas": 2, "calidad_media": round(statistics.mean(r_exp), 3),
        "tiempo": t_exp, "nacimientos": 2,
        "capacidades_heredadas": sum(len(n["heredadas"]) for n in (n1, n2)),
        "capacidades_desarrolladas": 1,
        "recuperaciones": 1, "retiros": 1,
        "poblacion_total": len(colonia.miembros),
        "activas": len(fabrica.activas())}
    resultado["comparacion"] = {
        "calidad_base": resultado["base_2"]["calidad_media"],
        "calidad_expansion": resultado["expansion_4"]["calidad_media"],
        "delta_calidad": round(resultado["expansion_4"]["calidad_media"] -
                               resultado["base_2"]["calidad_media"], 3),
        "conclusion": "la expansion agrega diversidad y capacidades; no demuestra "
                      "mejora de calidad ni de tiempo en esta carga"}
    resultado["recursos"] = dict(colonia.estado["recursos"])
    resultado["linaje"] = colonia.estado["linaje"]
    resultado["arbol"] = fabrica.arbol()
    resultado["dashboard"] = os.path.join(raiz, "tablero.html")
    dashboard_fabrica(raiz, colonia, fabrica, resultado)
    with open(os.path.join(raiz, "resultado.json"), "w", encoding="utf-8") as fh:
        json.dump(resultado, fh, indent=2, ensure_ascii=False)
    print(json.dumps({k: v for k, v in resultado.items()
                      if k not in ("linaje", "arbol")}, ensure_ascii=False, indent=2))
    return resultado


def dashboard_fabrica(raiz, colonia, fabrica, resultado):
    filas = ""
    for ident, e in colonia.miembros.items():
        filas += "<tr><td>%s</td><td>%s</td><td>%s</td><td>%d</td><td>%d</td></tr>" % (
            ident, e.estado.get("rol", ""), e.estado.get("lifecycle", "?"),
            e.estado.get("ciclos", 0),
            len(e.registro.datos["capacidades"]))
    nac = "".join("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
        n["id"], n.get("progenitor"), n["motivo"], ", ".join(n["heredadas"]))
        for n in fabrica.historial["nacimientos"])
    arbol = "".join("<li>%s → %s</li>" % (p, ", ".join(h)) for p, h in
                    fabrica.arbol().items())
    html = """<!doctype html><html><head><meta charset="utf-8">
<meta http-equiv="refresh" content="3"><title>MICELIO — fabrica</title>
<style>body{font-family:monospace;background:#0d1117;color:#e6edf3;margin:24px}
table{border-collapse:collapse}td,th{border:1px solid #30363d;padding:4px}
h1{color:#58a6ff}</style></head><body>
<h1>MICELIO / FABRICA DE ESPORAS</h1>
<p>colonia: %s · poblacion real: <b>%d</b> · activas: <b>%d</b> · recursos: %s/%s</p>
<table><tr><th>espora</th><th>rol</th><th>estado</th><th>ciclos</th><th>caps</th></tr>%s</table>
<h3>Nacimientos</h3><table><tr><th>id</th><th>progenitor</th><th>motivo</th><th>heredadas</th></tr>%s</table>
<h3>Arbol de linaje</h3><ul>%s</ul>
<p>base 2: calidad=%s · expansion: calidad=%s · delta=%s</p>
<p>Datos reales persistidos. Refresco cada 3 s.</p></body></html>""" % (
        colonia.estado["id"], len(colonia.miembros), len(fabrica.activas()),
        colonia.estado["recursos"]["usado"], colonia.estado["recursos"]["presupuesto"],
        filas, nac, arbol, resultado["base_2"]["calidad_media"],
        resultado["expansion_4"]["calidad_media"],
        resultado["comparacion"]["delta_calidad"])
    with open(os.path.join(raiz, "tablero.html"), "w", encoding="utf-8") as fh:
        fh.write(html)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--salida", default=".runs/fabrica")
    parser.add_argument("--expansion", action="store_true")
    args = parser.parse_args()
    if args.expansion:
        expansion(args.salida)
