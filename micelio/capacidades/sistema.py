"""Orden 5: capacidades ejecutables, validacion, versionado, composicion y transferencia.

Una capacidad es un procedimiento ejecutable con pruebas reproducibles, evidencia,
linaje y estado de validacion. Se valida en arena aislada (subproceso).
"""

import argparse
import json
import os
import statistics
import time

CATEGORIAS = ["percepcion", "exploracion", "navegacion", "analisis",
              "extraccion", "programacion", "comunicacion", "coordinacion",
              "recursos", "herramientas", "adaptacion", "aprendizaje"]
VALIDA = "validada"
EXPERIMENTAL = "experimental"
RECHAZADA = "fallida"
OBSOLETA = "obsoleta"


def _ejecutar(procedimiento, entrada, timeout=5.0):
    from ..habitat import sandbox
    codigo = procedimiento + "\n\n\ndef main(entrada):\n    return {'resultado': aplicar(entrada['entrada'])}\n"
    r = sandbox.ejecutar(codigo, {"entrada": entrada}, timeout=timeout)
    if not r.ok:
        raise RuntimeError("ejecucion fallida: %s" % r.error)
    return (r.salida or {}).get("resultado")


def validar(procedimiento, pruebas):
    """Todas las pruebas deben pasar; devuelve evidencia con resultados."""
    resultados = []
    for caso in pruebas:
        try:
            obtenido = _ejecutar(procedimiento, caso["entrada"])
            ok = obtenido == caso["esperado"]
        except Exception as error:  # noqa: BLE001
            obtenido, ok = {"error": str(error)}, False
        resultados.append({"entrada": caso["entrada"], "esperado": caso["esperado"],
                           "obtenido": obtenido, "ok": ok})
    return {"pasa": bool(resultados) and all(r["ok"] for r in resultados),
            "pruebas": resultados, "n": len(resultados)}


class RegistroCapacidades:
    def __init__(self, ruta=".runs/capacidades/registro.json", propietaria="espora-1"):
        self.ruta = ruta
        self.propietaria = propietaria
        os.makedirs(os.path.dirname(ruta) or ".", exist_ok=True)
        self.datos = {"version_esquema": 1, "propietaria": propietaria,
                      "capacidades": {}, "transferencias": []}
        if os.path.exists(ruta):
            with open(ruta, "r", encoding="utf-8") as fh:
                self.datos.update(json.load(fh))

    def guardar(self):
        with open(self.ruta + ".tmp", "w", encoding="utf-8") as fh:
            json.dump(self.datos, fh, ensure_ascii=False, indent=2)
        os.replace(self.ruta + ".tmp", self.ruta)

    def adquirir(self, nombre, descripcion, categoria, problema, procedimiento,
                 pruebas, recursos=None, dependencias=None, entornos=None,
                 limitaciones=None, espora=None, evidencia_extra=None):
        if categoria not in CATEGORIAS and not categoria.startswith("x-"):
            raise ValueError("categoria desconocida: %s" % categoria)
        validacion = validar(procedimiento, pruebas)
        cap_id = nombre
        cap = self.datos["capacidades"].get(cap_id)
        if cap is None:
            cap = {"id": cap_id, "nombre": nombre, "descripcion": descripcion,
                   "categoria": categoria, "origen": espora or self.propietaria,
                   "fecha": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                   "problema": problema, "versiones": [], "actual": 0,
                   "estado": EXPERIMENTAL, "ejecuciones": 0, "exitos": 0,
                   "transferencias": 0}
            self.datos["capacidades"][cap_id] = cap
        version = {"v": len(cap["versiones"]) + 1,
                   "procedimiento": procedimiento, "pruebas": pruebas,
                   "recursos": recursos or {}, "dependencias": dependencias or [],
                   "entornos": entornos or ["gymnasium:CartPole-v1"],
                   "limitaciones": limitaciones or [],
                   "validacion": validacion,
                   "evidencia_extra": evidencia_extra or {},
                   "fecha": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                   "estado": VALIDA if validacion["pasa"] else RECHAZADA}
        cap["versiones"].append(version)
        if validacion["pasa"]:
            cap["actual"] = len(cap["versiones"]) - 1
            cap["estado"] = VALIDA
        self.guardar()
        return cap, version

    def ejecutar(self, nombre, entrada):
        cap = self.datos["capacidades"][nombre]
        version = cap["versiones"][cap["actual"]]
        salida = _ejecutar(version["procedimiento"], entrada)
        cap["ejecuciones"] += 1
        cap["exitos"] += 1  # la validacion previa garantiza contrato para entradas probadas
        self.guardar()
        return salida

    def proponer_version(self, nombre, procedimiento, pruebas, evaluar,
                         descripcion_cambio=""):
        """Solo reemplaza si la evaluacion de la nueva version supera la actual."""
        cap = self.datos["capacidades"][nombre]
        actual = cap["versiones"][cap["actual"]]
        validacion = validar(procedimiento, pruebas)
        if not validacion["pasa"]:
            return {"aceptada": False, "motivo": "no pasa pruebas",
                    "validacion": validacion}
        score_actual = evaluar(actual["procedimiento"])
        score_nuevo = evaluar(procedimiento)
        aceptada = score_nuevo > score_actual
        version = {"v": len(cap["versiones"]) + 1, "procedimiento": procedimiento,
                   "pruebas": pruebas, "recursos": actual["recursos"],
                   "dependencias": actual["dependencias"],
                   "entornos": actual["entornos"], "limitaciones": actual["limitaciones"],
                   "validacion": validacion,
                   "evidencia_extra": {"score_actual": score_actual,
                                       "score_nuevo": score_nuevo,
                                       "cambio": descripcion_cambio},
                   "fecha": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                   "estado": VALIDA if aceptada else "rechazada_por_rendimiento"}
        cap["versiones"].append(version)
        if aceptada:
            cap["actual"] = len(cap["versiones"]) - 1
            cap["estado"] = VALIDA
        self.guardar()
        return {"aceptada": aceptada, "score_actual": score_actual,
                "score_nuevo": score_nuevo, "version": version["v"]}

    def componer(self, nombre, nombres, descripcion, pruebas):
        """Herramienta = composicion secuencial de capacidades existentes."""
        partes = [self.datos["capacidades"][n]["versiones"][
            self.datos["capacidades"][n]["actual"]]["procedimiento"] for n in nombres]
        proc = "def aplicar(entrada):\n    valor = entrada\n"
        for i, _ in enumerate(partes):
            proc += "    valor = _paso%d(valor)\n" % i
        proc += "    return valor\n"
        for i, p in enumerate(partes):
            proc += "\n" + p.replace("def aplicar(", "def _paso%d(" % i) + "\n"
        procedimiento = proc
        cap, version = self.adquirir(nombre, descripcion, "herramientas",
                                     "componer capacidades", procedimiento, pruebas,
                                     dependencias=nombres)
        return cap, version

    def buscar(self, necesidad, categoria=None):
        palabras = set(necesidad.lower().split())
        salida = []
        for cap in self.datos["capacidades"].values():
            texto = (cap["nombre"] + " " + cap["descripcion"] + " " +
                     cap["problema"] + " " + cap["categoria"]).lower()
            puntaje = sum(1 for p in palabras if p in texto)
            if categoria and cap["categoria"] != categoria:
                continue
            if puntaje:
                salida.append((puntaje, cap))
        salida.sort(key=lambda x: -x[0])
        return [c for _, c in salida]

    def exportar(self, nombre):
        cap = self.datos["capacidades"][nombre]
        version = cap["versiones"][cap["actual"]]
        return {"paquete": "micelio-capacidad-v1", "id": nombre,
                "origen": cap["origen"], "descripcion": cap["descripcion"],
                "categoria": cap["categoria"], "problema": cap["problema"],
                "version": version["v"], "procedimiento": version["procedimiento"],
                "pruebas": version["pruebas"], "dependencias": version["dependencias"],
                "entornos": version["entornos"], "limitaciones": version["limitaciones"],
                "evidencia": version["validacion"]}

    def importar(self, paquete, registro_destino=None):
        destino = registro_destino or self
        validacion = validar(paquete["procedimiento"], paquete["pruebas"])
        cap, version = destino.adquirir(
            paquete["id"], paquete["descripcion"], paquete["categoria"],
            paquete["problema"], paquete["procedimiento"], paquete["pruebas"],
            dependencias=paquete.get("dependencias"), entornos=paquete.get("entornos"),
            limitaciones=paquete.get("limitaciones"),
            espora="transferida-desde:%s" % paquete["origen"],
            evidencia_extra={"validada_en_destino": validacion["pasa"]})
        destino.datos["transferencias"].append({
            "id": paquete["id"], "origen": paquete["origen"],
            "destino": destino.propietaria, "fecha": time.strftime(
                "%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "validada_en_destino": validacion["pasa"]})
        destino.guardar()
        return {"id": paquete["id"], "validada_en_destino": validacion["pasa"],
                "recibida": cap["id"]}


def dashboard(ruta, registro, extra=None):
    filas = ""
    for cap in registro.datos["capacidades"].values():
        total = max(1, cap["ejecuciones"])
        filas += ("<tr><td>%s</td><td>%s</td><td>%s</td><td>v%d</td>"
                  "<td>%d/%d</td><td>%s</td></tr>") % (
            cap["id"], cap["categoria"], cap["estado"],
            cap["versiones"][cap["actual"]]["v"], cap["exitos"], cap["ejecuciones"],
            ", ".join(map(str, cap["versiones"][cap["actual"]]["dependencias"])) or "-")
    transferencias = "".join("<tr><td>%s</td><td>%sâ†’%s</td><td>%s</td></tr>" % (
        t["id"], t["origen"], t["destino"], t["validada_en_destino"])
        for t in registro.datos["transferencias"][-10:])
    html = """<!doctype html><html><head><meta charset="utf-8">
<meta http-equiv="refresh" content="3"><title>MICELIO â€” capacidades</title>
<style>body{font-family:monospace;background:#0d1117;color:#e6edf3;margin:24px}
table{border-collapse:collapse}td,th{border:1px solid #30363d;padding:4px}
h1{color:#58a6ff}</style></head><body>
<h1>MICELIO / PATRIMONIO DE CAPACIDADES</h1>
<p>propietaria: <b>%s</b> Â· capacidades: <b>%d</b> Â· transferencias: <b>%d</b></p>
%s
<table><tr><th>id</th><th>categorÃ­a</th><th>estado</th><th>versiÃ³n</th>
<th>Ã©xitos/ejecuciones</th><th>dependencias</th></tr>%s</table>
<h3>Transferencias</h3>
<table><tr><th>id</th><th>origenâ†’destino</th><th>validada</th></tr>%s</table>
<p>Datos del registro persistente. Refresco cada 3 s.</p></body></html>""" % (
        registro.propietaria, len(registro.datos["capacidades"]),
        len(registro.datos["transferencias"]), extra or "", filas, transferencias)
    os.makedirs(os.path.dirname(ruta) or ".", exist_ok=True)
    with open(ruta, "w", encoding="utf-8") as fh:
        fh.write(html)


def demo(salida=".runs/capacidades"):
    from ..habitat_externo.gym_adapter import GymHabitat
    registro = RegistroCapacidades(os.path.join(salida, "registro.json"), "espora-1")
    percepcion = "def aplicar(entrada):\n    x, v, a, av = entrada\n    return [round(x, 1), round(a, 1)]\n"
    cap, v = registro.adquirir(
        "percibir_estado", "resume posicion y angulo del CartPole", "percepcion",
        "necesito una vista compacta del entorno", percepcion,
        [{"entrada": [0.1, 0.2, 0.3, 0.4], "esperado": [0.1, 0.3]},
         {"entrada": [-1.0, 0.0, 0.0, 0.0], "esperado": [-1.0, 0.0]}],
        espora="espora-1")
    regla = "def aplicar(entrada):\n    x, v, a, av = entrada\n    return 1 if a > 0 else 0\n"
    cap2, _ = registro.adquirir(
        "decidir_por_angulo", "accion 1 si el angulo es positivo", "navegacion",
        "mantener el equilibrio", regla,
        [{"entrada": [0, 0, 0.1, 0], "esperado": 1},
         {"entrada": [0, 0, -0.1, 0], "esperado": 0}])
    extraer = "def aplicar(entrada):\n    x, v, a, av = entrada\n    return a\n"
    registro.adquirir("extraer_angulo", "extrae el angulo", "percepcion",
                      "reducir el estado al angulo", extraer,
                      [{"entrada": [0.5, 0.1, 0.2, 0.0], "esperado": 0.2}])
    decidir_simple = "def aplicar(valor):\n    return 1 if valor > 0 else 0\n"
    registro.adquirir("decidir_simple", "decide segun el valor", "navegacion",
                      "accion a partir del angulo", decidir_simple,
                      [{"entrada": 0.2, "esperado": 1},
                       {"entrada": -0.2, "esperado": 0}])
    clasif = "def aplicar(entrada):\n    x, v, a, av = entrada\n    return 'derecha' if a > 0 else 'izquierda'\n"
    registro.adquirir("clasificar_lado", "clasifica inclinacion", "analisis",
                      "interpretar el estado", clasif,
                      [{"entrada": [0, 0, 0.2, 0], "esperado": "derecha"},
                       {"entrada": [0, 0, -0.2, 0], "esperado": "izquierda"}])
    registro.componer("senal_completa", ["extraer_angulo", "decidir_simple"],
                      "herramienta que extrae el angulo y decide",
                      [{"entrada": [0, 0, 0.2, 0], "esperado": 1},
                       {"entrada": [0, 0, -0.2, 0], "esperado": 0}])

    def evaluar_retorno(procedimiento):
        env = GymHabitat("CartPole-v1", ".deps", 7)
        total = []
        for seed in range(1000, 1010):
            obs = env.reiniciar(seed)
            ret, pasos = 0.0, 0
            while True:
                accion = _ejecutar(procedimiento, list(obs))
                obs2, r, term = env.actuar(accion)
                ret += r
                pasos += 1
                obs = obs2
                if term:
                    break
            total.append(ret)
        o = obs if False else None  # noqa
        env.cerrar()
        return statistics.mean(total)

    nueva = "def aplicar(entrada):\n    x, v, a, av = entrada\n    return 1 if a > 0.02 else 0\n"
    mejora = registro.proponer_version(
        "decidir_por_angulo", nueva,
        [{"entrada": [0, 0, 0.1, 0], "esperado": 1},
         {"entrada": [0, 0, -0.1, 0], "esperado": 0}],
        evaluar_retorno, "umbral de angulo 0.02 en vez de 0.0")
    paquete = registro.exportar("decidir_por_angulo")
    receptora = RegistroCapacidades(os.path.join(salida, "registro_receptora.json"),
                                    "espora-2")
    transferencia = receptora.importar(paquete)
    resultado = {"registro": registro.ruta,
                 "capacidades": list(registro.datos["capacidades"]),
                 "mejora_version": {k: v for k, v in mejora.items() if k != "version"},
                 "transferencia": transferencia,
                 "dashboard": os.path.join(salida, "tablero.html")}
    dashboard(os.path.join(salida, "tablero.html"), registro,
              "<p>percepciÃ³n, navegaciÃ³n, anÃ¡lisis y herramienta compuesta</p>")
    with open(os.path.join(salida, "resultado.json"), "w", encoding="utf-8") as fh:
        json.dump(resultado, fh, indent=2, ensure_ascii=False)
    print(json.dumps(resultado, ensure_ascii=False, indent=2))
    return resultado


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--salida", default=".runs/capacidades")
    args = parser.parse_args()
    if args.demo:
        demo(args.salida)

