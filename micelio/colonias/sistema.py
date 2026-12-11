"""Orden 6: segunda espora, diversidad funcional y mision colectiva.

Exploradora: explora CartPole, mide una limitacion y formula un problema.
Constructora: investiga, construye una herramienta, la valida y la transfiere.
La exploradora valida la capacidad en su propio contexto antes de conservarla.
"""

import argparse
import json
import os
import statistics
import time

from ..capacidades.sistema import RegistroCapacidades, dashboard as dash_cap
from ..habitat_externo.gym_adapter import GymHabitat

MISION_1 = "explorar el habitat, medir limitaciones y formular problemas"
MISION_2 = "construir y validar herramientas para problemas recibidos"


class Comunicacion:
    def __init__(self, ruta):
        self.ruta = ruta
        os.makedirs(os.path.dirname(ruta) or ".", exist_ok=True)
        if not os.path.exists(ruta):
            open(ruta, "w", encoding="utf-8").close()

    def _leer(self):
        with open(self.ruta, "r", encoding="utf-8") as fh:
            return [json.loads(l) for l in fh if l.strip()]

    def _escribir(self, mensajes):
        with open(self.ruta, "w", encoding="utf-8") as fh:
            for m in mensajes:
                fh.write(json.dumps(m, ensure_ascii=False) + "\n")

    def enviar(self, origen, destino, tipo, contenido, proposito):
        mensajes = self._leer()
        mensaje = {"id": "msg-%d" % (len(mensajes) + 1), "origen": origen,
                   "destino": destino, "tipo": tipo, "contenido": contenido,
                   "proposito": proposito,
                   "fecha": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                   "estado": "entregado", "resultado": None}
        mensajes.append(mensaje)
        self._escribir(mensajes)
        return mensaje

    def pendientes(self, destino):
        mensajes = self._leer()
        salida = [m for m in mensajes if m["destino"] == destino and m["estado"] == "entregado"]
        for m in salida:
            m["estado"] = "leido"
        self._escribir(mensajes)
        return salida

    def responder(self, mensaje_id, resultado, estado="respondido"):
        mensajes = self._leer()
        for m in mensajes:
            if m["id"] == mensaje_id:
                m["resultado"] = resultado
                m["estado"] = estado
        self._escribir(mensajes)

    def todos(self):
        return self._leer()


class Espora:
    def __init__(self, carpeta, identidad, rol, mision):
        self.carpeta = carpeta
        os.makedirs(carpeta, exist_ok=True)
        self.ruta_estado = os.path.join(carpeta, "estado.json")
        self.estado = self._cargar()
        self.identidad = self.estado.get("identidad") or identidad
        self.estado.update({"identidad": self.identidad, "rol": rol, "mision": mision,
                            "ciclos": self.estado.get("ciclos", 0),
                            "acciones": self.estado.get("acciones", 0),
                            "aprendizajes": self.estado.get("aprendizajes", 0),
                            "mensajes_enviados": self.estado.get("mensajes_enviados", 0),
                            "capacidades": self.estado.get("capacidades", []),
                            "errores": self.estado.get("errores", 0)})
        self.registro = RegistroCapacidades(os.path.join(carpeta, "capacidades.json"),
                                            self.identidad)

    def _cargar(self):
        ruta = os.path.join(self.carpeta, "estado.json")
        if os.path.exists(ruta):
            with open(ruta, "r", encoding="utf-8") as fh:
                return json.load(fh)
        return {}

    def guardar(self):
        with open(self.ruta_estado + ".tmp", "w", encoding="utf-8") as fh:
            json.dump(self.estado, fh, ensure_ascii=False, indent=2)
        os.replace(self.ruta_estado + ".tmp", self.ruta_estado)
        self.registro.guardar()

    def aprender(self, descripcion, detalle=None):
        self.estado["aprendizajes"] += 1
        self.estado.setdefault("historial_aprendizaje", []).append(
            {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
             "descripcion": descripcion, "detalle": detalle or {}})
        self.estado["historial_aprendizaje"] = self.estado["historial_aprendizaje"][-100:]


def _compilar(procedimiento):
    espacio = {}
    exec(procedimiento, {"__builtins__": __builtins__}, espacio)
    return espacio["aplicar"]


def _evaluar_politica(procedimiento, semillas, max_pasos=500):
    aplicar = _compilar(procedimiento)
    env = GymHabitat("CartPole-v1", ".deps", 7)
    retornos = []
    for semilla in semillas:
        obs = env.reiniciar(semilla)
        ret, pasos = 0.0, 0
        while pasos < max_pasos:
            accion = aplicar(list(obs))
            obs, r, terminado = env.actuar(accion)
            ret += r
            pasos += 1
            if terminado:
                break
        retornos.append(ret)
    env.cerrar()
    return retornos


def _estado_cartpole(procedimiento):
    return {"percepcion": "angulo y velocidad angular", "acciones": [0, 1]}


def mision_colectiva(salida=".runs/colonias", episodios_exploracion=3):
    comm = Comunicacion(os.path.join(salida, "mensajes.jsonl"))
    exp = Espora(os.path.join(salida, "espora_1"), "espora-1-exploradora",
                 "exploradora", MISION_1)
    con = Espora(os.path.join(salida, "espora_2"), "espora-2-constructora",
                 "constructora", MISION_2)
    resultado = {"identidades": {"exploradora": exp.identidad,
                                 "constructora": con.identidad}}

    # 1) Exploradora mide su politica actual y formula una limitacion real.
    regla_actual = ("def aplicar(entrada):\n    x, v, a, av = entrada\n"
                    "    return 1 if a > 0 else 0\n")
    if "regla_angulo" not in exp.registro.datos["capacidades"]:
        exp.registro.adquirir("regla_angulo", "accion segun signo del angulo",
                              "navegacion", "mantener equilibrio", regla_actual,
                              [{"entrada": [0, 0, 0.1, 0], "esperado": 1},
                               {"entrada": [0, 0, -0.1, 0], "esperado": 0}],
                              espora=exp.identidad)
    base = statistics.mean(_evaluar_politica(regla_actual, range(300, 310)))
    exp.estado["ciclos"] += episodios_exploracion
    exp.estado["acciones"] += episodios_exploracion
    exp.aprender("medida la limitacion de la regla de angulo",
                 {"retorno_medio": base, "semillas": 10})
    limitacion = {"habitat": "CartPole-v1", "retorno_actual": round(base, 3),
                  "problema": "la regla de signo de angulo no alcanza retorno alto",
                  "evidencia": "10 semillas held-in 300-309"}
    mensaje_problema = comm.enviar(exp.identidad, con.identidad, "problema",
                                   limitacion, "solicitar herramienta de control")
    exp.estado["mensajes_enviados"] += 1
    exp.guardar()
    resultado["descubrimiento"] = {"problema": limitacion,
                                   "mensaje": mensaje_problema["id"]}

    # 2) Constructora recibe el problema y construye/valida candidatos.
    recibidos = comm.pendientes(con.identidad)
    resultado["solicitud_recibida"] = [m["id"] for m in recibidos]
    candidatos = [-2.0, -1.0, -0.5, 0.0, 0.5, 1.0, 2.0]
    evaluados = {}
    for k in candidatos:
        proc = ("def aplicar(entrada):\n    x, v, a, av = entrada\n"
                "    return 1 if a + (%.1f) * av > 0 else 0\n" % k)
        evaluados[k] = statistics.mean(_evaluar_politica(proc, range(100, 110)))
    mejor_k = max(evaluados, key=lambda k: evaluados[k])
    mejor_proc = ("def aplicar(entrada):\n    x, v, a, av = entrada\n"
                  "    return 1 if a + (%.1f) * av > 0 else 0\n" % mejor_k)
    cap, version = con.registro.adquirir(
        "decidir_angulo_velocidad", "accion segun angulo corregido por velocidad",
        "navegacion", limitacion["problema"], mejor_proc,
        [{"entrada": [0, 0, 0.1, 0], "esperado": 1},
         {"entrada": [0, 0, -0.1, 0], "esperado": 0}],
        espora=con.identidad,
        evidencia_extra={"candidatos": {str(k): round(v, 3) for k, v in evaluados.items()},
                         "elegido": mejor_k})
    con.estado["ciclos"] += len(candidatos)
    con.estado["acciones"] += len(candidatos)
    con.aprender("construida herramienta a partir del problema recibido",
                 {"mejor_k": mejor_k, "score_validacion": evaluados[mejor_k]})
    con.estado["capacidades"].append("decidir_angulo_velocidad")
    paquete = con.registro.exportar("decidir_angulo_velocidad")
    mensaje_cap = comm.enviar(con.identidad, exp.identidad, "capacidad", paquete,
                              "entregar herramienta validada para el problema")
    con.estado["mensajes_enviados"] += 1
    con.guardar()
    resultado["construccion"] = {"candidatos": {str(k): round(v, 3) for k, v in evaluados.items()},
                                 "elegido_k": mejor_k, "mensaje": mensaje_cap["id"]}

    # 3) Exploradora recibe, valida en su contexto y mide antes/despues.
    paquetes = comm.pendientes(exp.identidad)
    paquete = next((m["contenido"] for m in paquetes if m["tipo"] == "capacidad"), None)
    if paquete is None:
        resultado["transferencia"] = {"recibida": False}
        exp.guardar(); con.guardar()
        return resultado
    transferencia = exp.registro.importar(paquete)
    despues = statistics.mean(_evaluar_politica(paquete["procedimiento"], range(300, 310)))
    mejora = despues - base
    exp.estado["ciclos"] += 10
    exp.estado["acciones"] += 10
    if mejora > 0:
        exp.registro.datos["capacidades"]["decidir_angulo_velocidad"]["estado"] = "validada"
        exp.aprender("capacidad transferida con mejora en contexto propio",
                     {"antes": base, "despues": despues, "mejora": mejora})
    else:
        exp.registro.datos["capacidades"]["decidir_angulo_velocidad"]["estado"] = "rechazada_utilidad"
        exp.aprender("capacidad transferida validada pero sin mejora; rechazada",
                     {"antes": base, "despues": despues, "mejora": mejora})
    exp.estado["capacidades"].append("decidir_angulo_velocidad (receptora)")
    comm.responder(mensaje_cap["id"], {"mejora": round(mejora, 3), "despues": round(despues, 3)})
    exp.guardar(); con.guardar()
    resultado["transferencia"] = {"recibida": True,
                                  "validada_en_destino": transferencia["validada_en_destino"],
                                  "antes": round(base, 3), "despues": round(despues, 3),
                                  "mejora": round(mejora, 3),
                                  "conservada": mejora > 0}
    dash_cap(os.path.join(exp.carpeta, "tablero.html"), exp.registro)
    dash_cap(os.path.join(con.carpeta, "tablero.html"), con.registro)
    resultado["mensajes"] = comm.todos()
    dashboard(salida, exp, con, resultado["mensajes"], resultado)
    with open(os.path.join(salida, "resultado.json"), "w", encoding="utf-8") as fh:
        json.dump(resultado, fh, indent=2, ensure_ascii=False)
    print(json.dumps({k: v for k, v in resultado.items() if k != "mensajes"},
                     ensure_ascii=False, indent=2))
    return resultado


def dashboard(salida, exp, con, mensajes, resultado):
    filas = "".join("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
        m["id"], m["origen"], m["destino"], m["tipo"]) for m in mensajes[-10:])
    resumen = "".join("<p>%s: %s</p>" % (k, v) for k, v in (
        ("mejora", resultado.get("transferencia", {}).get("mejora")),
        ("conservada", resultado.get("transferencia", {}).get("conservada"))) if v is not None)
    html = """<!doctype html><html><head><meta charset="utf-8">
<meta http-equiv="refresh" content="3"><title>MICELIO — dos esporas</title>
<style>body{font-family:monospace;background:#0d1117;color:#e6edf3;margin:24px}
table{border-collapse:collapse}td,th{border:1px solid #30363d;padding:4px}
h1{color:#58a6ff}</style></head><body>
<h1>MICELIO / DOS ESPORAS</h1>
<p>exploradora: <b>%s</b> · rol: %s · mision: %s</p>
<p>constructora: <b>%s</b> · rol: %s · mision: %s</p>
<table><tr><th></th><th>exploradora</th><th>constructora</th></tr>
<tr><td>ciclos</td><td>%d</td><td>%d</td></tr>
<tr><td>acciones</td><td>%d</td><td>%d</td></tr>
<tr><td>aprendizajes</td><td>%d</td><td>%d</td></tr>
<tr><td>mensajes</td><td>%d</td><td>%d</td></tr></table>
<p>descubrimiento: %s</p><p>construccion: %s</p>%s
<h3>Mensajes</h3>
<table><tr><th>id</th><th>origen</th><th>destino</th><th>tipo</th></tr>%s</table>
<p>Datos de estados persistidos. Refresco cada 3 s.</p></body></html>""" % (
        exp.identidad, exp.estado["rol"], exp.estado["mision"],
        con.identidad, con.estado["rol"], con.estado["mision"],
        exp.estado["ciclos"], con.estado["ciclos"], exp.estado["acciones"],
        con.estado["acciones"], exp.estado["aprendizajes"], con.estado["aprendizajes"],
        exp.estado["mensajes_enviados"], con.estado["mensajes_enviados"],
        resultado.get("descubrimiento"), resultado.get("construccion"),
        resumen, filas)
    with open(os.path.join(salida, "tablero.html"), "w", encoding="utf-8") as fh:
        fh.write(html)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--salida", default=".runs/colonias")
    parser.add_argument("--episodios", type=int, default=3)
    args = parser.parse_args()
    mision_colectiva(args.salida, args.episodios)
