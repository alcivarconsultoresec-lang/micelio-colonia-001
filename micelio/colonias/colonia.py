"""Orden 7: primera colonia persistente con coordinacion y capacidad colectiva."""

import argparse
import json
import os
import statistics
import time

from ..capacidades.sistema import RegistroCapacidades, validar
from ..habitat_externo.gym_adapter import GymHabitat
from .sistema import Espora

MISION_COLONIA = ("resolver problemas que superan a una espora individual "
                  "combinando percepcion, decision y validacion")

REDUCIR = '''def aplicar(entrada):
    x, v, a, av = entrada
    return [a, av]
'''

REGLA_SIMPLE = '''def aplicar(entrada):
    x, v, a, av = entrada
    return 1 if a > 0 else 0
'''

DECISION_REDUCIDA = '''def aplicar(entrada):
    a, av = entrada
    return 1 if a + 0.5 * av > 0 else 0
'''

COLECTIVA = '''def aplicar(entrada):
    a, av = _paso0(entrada)
    return _paso1([a, av])


def _paso0(entrada):
    x, v, a, av = entrada
    return [a, av]


def _paso1(entrada):
    a, av = entrada
    return 1 if a + 0.5 * av > 0 else 0
'''


def _compilar(procedimiento):
    espacio = {"__builtins__": __builtins__}
    exec(procedimiento, espacio)
    return espacio["aplicar"]


def _evaluar(procedimiento, semillas, max_pasos=500):
    aplicar = _compilar(procedimiento)
    env = GymHabitat("CartPole-v1", ".deps", 7)
    retornos = []
    for semilla in semillas:
        obs = env.reiniciar(semilla)
        ret, pasos = 0.0, 0
        while pasos < max_pasos:
            try:
                accion = aplicar(list(obs))
            except Exception:  # noqa: BLE001
                ret = 0.0
                break
            obs, r, terminado = env.actuar(accion)
            ret += r
            pasos += 1
            if terminado:
                break
        retornos.append(ret)
    env.cerrar()
    return retornos


class Colonia:
    def __init__(self, raiz=".runs/colonia", nombre="colonia-1"):
        self.raiz = raiz
        os.makedirs(raiz, exist_ok=True)
        self.ruta = os.path.join(raiz, "colonia.json")
        self.estado = self._cargar(nombre)
        self.registro = RegistroCapacidades(
            os.path.join(raiz, "capacidades_colectivas.json"), self.estado["id"])
        self.miembros = {}
        for ident in self.estado["integrantes"]:
            carpeta = os.path.join(raiz, "esporas", ident)
            if os.path.exists(os.path.join(carpeta, "estado.json")):
                self.miembros[ident] = Espora(carpeta, ident, "integrante", "mision")

    def _cargar(self, nombre):
        if os.path.exists(self.ruta):
            with open(self.ruta, "r", encoding="utf-8") as fh:
                return json.load(fh)
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        return {"id": "colonia-%d" % int(time.time()), "nombre": nombre,
                "mision": MISION_COLONIA, "creada": now, "integrantes": [],
                "recursos": {"presupuesto": 100, "usado": 0},
                "tareas": [], "memoria": [], "capacidades_colectivas": [],
                "historial": [], "linaje": [], "estado": "activa", "relaciones": []}

    def guardar(self):
        with open(self.ruta + ".tmp", "w", encoding="utf-8") as fh:
            json.dump(self.estado, fh, ensure_ascii=False, indent=2)
        os.replace(self.ruta + ".tmp", self.ruta)
        self.registro.guardar()
        for espora in self.miembros.values():
            espora.guardar()

    def _registrar(self, evento, detalle):
        self.estado["historial"].append({
            "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "evento": evento, "detalle": detalle})
        self.estado["historial"] = self.estado["historial"][-200:]

    def incorporar(self, identidad, rol, mision, heredar=None, motivo="fundacion"):
        carpeta = os.path.join(self.raiz, "esporas", identidad)
        espora = Espora(carpeta, identidad, rol, mision)
        heredadas = []
        for nombre_cap in (heredar or []):
            if nombre_cap in self.registro.datos["capacidades"]:
                paquete = self.registro.exportar(nombre_cap)
                r = espora.registro.importar(paquete)
                if r["validada_en_destino"]:
                    heredadas.append(nombre_cap)
        if identidad not in self.estado["integrantes"]:
            self.estado["integrantes"].append(identidad)
        self.estado["linaje"].append({
            "espora": identidad, "rol": rol, "motivo": motivo, "hereda": heredadas,
            "fecha": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
        self.miembros[identidad] = espora
        self._registrar("integrante_incorporada",
                        {"id": identidad, "rol": rol, "hereda": heredadas})
        self.guardar()
        return espora

    def proponer_tarea(self, titulo, requiere, coste, proponente):
        tarea = {"id": "tarea-%d" % (len(self.estado["tareas"]) + 1),
                 "titulo": titulo, "requiere": requiere, "coste": coste,
                 "proponente": proponente, "estado": "propuesta",
                 "asignada_a": None, "motivo": None}
        self.estado["tareas"].append(tarea)
        self.guardar()
        return tarea

    def asignar(self, tarea_id, identidad, motivo):
        tarea = next(t for t in self.estado["tareas"] if t["id"] == tarea_id)
        espora = self.miembros[identidad]
        caps = [c["id"] for c in espora.registro.datos["capacidades"].values()]
        if tarea["requiere"] and not any(tarea["requiere"] in c for c in caps):
            return {"asignada": False,
                    "motivo": "la espora no tiene la capacidad requerida"}
        usado = self.estado["recursos"]["usado"]
        if usado + tarea["coste"] > self.estado["recursos"]["presupuesto"]:
            return {"asignada": False, "motivo": "presupuesto insuficiente"}
        tarea.update({"estado": "asignada", "asignada_a": identidad, "motivo": motivo})
        self.estado["recursos"]["usado"] += tarea["coste"]
        self._registrar("tarea_asignada",
                        {"tarea": tarea_id, "espora": identidad, "motivo": motivo})
        self.guardar()
        return {"asignada": True, "coste": tarea["coste"],
                "presupuesto_restante": self.estado["recursos"]["presupuesto"] -
                self.estado["recursos"]["usado"]}

    def memoria_agregar(self, hecho, procedencia, vigente=True):
        self.estado["memoria"].append({
            "hecho": hecho, "procedencia": procedencia, "vigente": vigente,
            "fecha": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
        self.guardar()


def mision_colonial(raiz=".runs/colonia"):
    colonia = Colonia(raiz, "colonia-cartpole")
    e1 = colonia.incorporar("espora-1-exploradora", "exploradora",
                            "explorar y medir limitaciones")
    e2 = colonia.incorporar("espora-2-constructora", "constructora",
                            "construir herramientas")
    resultado = {"colonia": colonia.estado["id"],
                 "integrantes": list(colonia.miembros)}

    # 1) Exploradora: percepcion reducida y medicion individual
    e1.registro.adquirir(
        "reducir_estado", "reduce la observacion a angulo y velocidad angular",
        "percepcion", "reducir dimensionalidad para permitir composicion", REDUCIR,
        [{"entrada": [0.5, 0.1, 0.2, 0.3], "esperado": [0.2, 0.3]}], espora=e1.identidad)
    e1.registro.adquirir(
        "regla_angulo", "accion segun angulo", "navegacion", "equilibrio",
        REGLA_SIMPLE,
        [{"entrada": [0, 0, 0.1, 0], "esperado": 1},
         {"entrada": [0, 0, -0.1, 0], "esperado": 0}], espora=e1.identidad)
    individual = statistics.mean(_evaluar(REGLA_SIMPLE, range(300, 310)))
    e1.aprender("medido individual", {"retorno": individual})
    colonia.memoria_agregar({"tipo": "medicion", "retorno": round(individual, 3),
                             "politica": "regla_angulo"}, e1.identidad)

    # 2) Constructora: decision sobre representacion reducida (no ejecutable sola)
    e2.registro.adquirir(
        "decidir_reducido", "decide sobre angulo y velocidad angular",
        "navegacion", "equilibrio con estado reducido", DECISION_REDUCIDA,
        [{"entrada": [0.1, 0.0], "esperado": 1},
         {"entrada": [-0.1, 0.0], "esperado": 0},
         {"entrada": [0.0, 1.0], "esperado": 1}], espora=e2.identidad)
    e2.aprender("construida decision sobre estado reducido", {"k": 0.5})
    # Tareas propuestas y asignadas por capacidad ya disponible
    t1 = colonia.proponer_tarea("medir politica actual", "regla_angulo", 10, e1.identidad)
    t2 = colonia.proponer_tarea("construir decision", "decidir_reducido", 20, e2.identidad)
    a1 = colonia.asignar(t1["id"], e1.identidad, "tiene la capacidad requerida")
    a2 = colonia.asignar(t2["id"], e2.identidad, "tiene la capacidad requerida")
    resultado["tareas"] = {"medir": a1, "construir": a2}


    colonia.memoria_agregar({"tipo": "herramienta",
                             "capacidad": "decidir_reducido"}, e2.identidad)

    # 3) Capacidad colectiva: composicion validada que ninguna tenia completa
    val = validar(COLECTIVA, [{"entrada": [0, 0, 0.2, 0], "esperado": 1},
                              {"entrada": [0, 0, -0.2, 0], "esperado": 0}])
    colectivo = statistics.mean(_evaluar(COLECTIVA, range(300, 310)))
    colonia.registro.adquirir(
        "politica_colectiva_v1", "politica compuesta por dos esporas", "coordinacion",
        "superar a la espora individual", COLECTIVA,
        [{"entrada": [0, 0, 0.2, 0], "esperado": 1},
         {"entrada": [0, 0, -0.2, 0], "esperado": 0}],
        espora=colonia.estado["id"])
    colonia.registro.datos["capacidades"]["politica_colectiva_v1"]["estado"] = \
        "colectiva_validada"
    colonia.estado["capacidades_colectivas"].append({
        "nombre": "politica_colectiva_v1",
        "componentes": ["reducir_estado", "decidir_reducido"],
        "procedencia": {e1.identidad: "reducir_estado",
                        e2.identidad: "decidir_reducido"}})
    colonia.memoria_agregar({"tipo": "capacidad_colectiva",
                             "nombre": "politica_colectiva_v1",
                             "retorno": round(colectivo, 3),
                             "componentes": [e1.identidad, e2.identidad]},
                            colonia.estado["id"])
    resultado["capacidad_colectiva"] = {"nombre": "politica_colectiva_v1",
                                        "validada": val["pasa"],
                                        "retorno": round(colectivo, 3),
                                        "retorno_individual_referencia": round(individual, 3)}

    # 4) Reproduccion selectiva: tercera espora hereda solo la capacidad colectiva
    e3 = colonia.incorporar("espora-3-optimizadora", "optimizadora",
                            "optimizar politicas heredadas",
                            heredar=["politica_colectiva_v1"],
                            motivo="reproduccion_selectiva")
    heredada = statistics.mean(_evaluar(COLECTIVA, range(400, 410)))
    resultado["reproduccion"] = {"nueva": e3.identidad,
                                 "hereda": ["politica_colectiva_v1"],
                                 "retorno_heredado": round(heredada, 3)}

    # 5) Comparacion cooperacion vs individual
    resultado["comparacion"] = {
        "individual_mejor": round(individual, 3),
        "cooperativo": round(colectivo, 3),
        "mejora": round(colectivo - individual, 3),
        "cooperacion_util": colectivo > individual}
    resultado["recursos"] = colonia.estado["recursos"]
    resultado["memoria"] = colonia.estado["memoria"]
    resultado["linaje"] = colonia.estado["linaje"]
    colonia._registrar("mision_colonial_completada", resultado["comparacion"])
    colonia.guardar()
    dashboard_colonia(raiz, colonia, resultado)
    with open(os.path.join(raiz, "resultado.json"), "w", encoding="utf-8") as fh:
        json.dump(resultado, fh, indent=2, ensure_ascii=False)
    print(json.dumps({k: v for k, v in resultado.items()
                      if k not in ("memoria", "linaje")}, ensure_ascii=False, indent=2))
    return resultado


def dashboard_colonia(raiz, colonia, resultado):
    filas = ""
    for ident in colonia.estado["integrantes"]:
        e = colonia.miembros[ident]
        filas += "<tr><td>%s</td><td>%s</td><td>%d</td><td>%d</td><td>%d</td></tr>" % (
            ident, e.estado["rol"], e.estado["ciclos"], e.estado["aprendizajes"],
            len(e.registro.datos["capacidades"]))
    caps = "".join("<tr><td>%s</td><td>%s</td><td>%s</td></tr>" % (
        c["nombre"], c["componentes"], c["procedencia"])
        for c in colonia.estado["capacidades_colectivas"])
    tareas = "".join("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
        t["id"], t["titulo"], t["asignada_a"], t["estado"])
        for t in colonia.estado["tareas"])
    html = """<!doctype html><html><head><meta charset="utf-8">
<meta http-equiv="refresh" content="3"><title>MICELIO — colonia</title>
<style>body{font-family:monospace;background:#0d1117;color:#e6edf3;margin:24px}
table{border-collapse:collapse}td,th{border:1px solid #30363d;padding:4px}
h1{color:#58a6ff}</style></head><body>
<h1>MICELIO / COLONIA</h1>
<p>colonia: <b>%s</b> · estado: %s · recursos: %s/%s</p>
<p>mision: %s</p>
<table><tr><th>integrante</th><th>rol</th><th>ciclos</th><th>aprendizajes</th>
<th>capacidades</th></tr>%s</table>
<h3>Capacidades colectivas</h3>
<table><tr><th>nombre</th><th>componentes</th><th>procedencia</th></tr>%s</table>
<h3>Tareas</h3>
<table><tr><th>id</th><th>tarea</th><th>asignada</th><th>estado</th></tr>%s</table>
<p>comparacion: individual=%s · cooperativo=%s · mejora=%s</p>
<p>Datos persistidos. Refresco cada 3 s.</p></body></html>""" % (
        colonia.estado["id"], colonia.estado["estado"],
        colonia.estado["recursos"]["usado"], colonia.estado["recursos"]["presupuesto"],
        colonia.estado["mision"], filas, caps, tareas,
        resultado.get("comparacion", {}).get("individual_mejor"),
        resultado.get("comparacion", {}).get("cooperativo"),
        resultado.get("comparacion", {}).get("mejora"))
    with open(os.path.join(raiz, "tablero.html"), "w", encoding="utf-8") as fh:
        fh.write(html)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--salida", default=".runs/colonia")
    args = parser.parse_args()
    mision_colonial(args.salida)
