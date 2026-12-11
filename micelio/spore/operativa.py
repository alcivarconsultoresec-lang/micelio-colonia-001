"""Orden 2: espora operativa continua, persistente y observable.

Ciclo: percibir -> interpretar -> decidir -> actuar -> consecuencia -> aprender.
La mision es acumular equidad neta aprendiendo, sin agotar recursos; el estado,
la identidad, la mision, la memoria y el linaje se conservan entre reinicios.
"""

import argparse
import json
import os
import time

from ..game001.escenarios import FAMILIAS
from .entorno import EntornoEspora
from .espora import Espora


MISION = ("acumular equidad neta con las acciones disponibles, aprender de la "
          "experiencia y conservar solo politicas con mejora validada")
FAMILIAS_OPERATIVAS = list(FAMILIAS)


class EsporaOperativa:
    def __init__(self, salida=".runs/operativa", semilla=7):
        self.salida = salida
        os.makedirs(salida, exist_ok=True)
        self.ruta_estado = os.path.join(salida, "estado.json")
        self.ruta_eventos = os.path.join(salida, "eventos.jsonl")
        self.ruta_dashboard = os.path.join(salida, "tablero.html")
        self.estado = self._cargar_estado()
        self.espora = self._cargar_espora(semilla)
        self.env = None
        self._reanudar_entorno()

    # ------------------------------------------------------------- persistencia
    def _cargar_estado(self):
        base = {"identidad": None, "mision": MISION, "ciclo": 0, "acciones": 0,
                "actualizaciones": 0, "errores": 0, "fallos_accion": 0,
                "equidad_inicial": 10000.0, "equidad": 10000.0, "arranque": None,
                "ultimo_ciclo_ts": None, "familia": FAMILIAS_OPERATIVAS[0],
                "semilla_episodio": 1, "acciones_episodio": [], "episodios": 0,
                "politica_activa": 0, "lineaje": [], "capacidades": [],
                "corriendo": False, "motivo_parada": None}
        if os.path.exists(self.ruta_estado):
            with open(self.ruta_estado, "r", encoding="utf-8") as fh:
                datos = json.load(fh)
                base.update(datos)
        return base

    def _cargar_espora(self, semilla):
        ruta = os.path.join(self.salida, "espora.json")
        if os.path.exists(ruta):
            espora = Espora.cargar(ruta, semilla)
            espora.epsilon = 0.10
            return espora
        espora = Espora(semilla=semilla, aprendizaje=True)
        self.estado["identidad"] = espora.identidad
        return espora

    def _reanudar_entorno(self):
        familia = self.estado["familia"]
        seed = self.estado["semilla_episodio"]
        self.env = EntornoEspora(familia, seed)
        # repeticion determinista de las acciones del episodio en curso
        for accion in list(self.estado.get("acciones_episodio", [])):
            if self.env.game.done:
                break
            if accion in self.env.obs["actions"]:
                self.env.actuar(accion)
        self.estado["equidad"] = self.env.game.equity()

    def _guardar(self, corriendo, motivo=None):
        self.estado["corriendo"] = corriendo
        self.estado["motivo_parada"] = motivo
        self.estado["equidad"] = float(self.env.game.equity())
        self.espora.guardar(os.path.join(self.salida, "espora.json"))
        with open(self.ruta_estado + ".tmp", "w", encoding="utf-8") as fh:
            json.dump(self.estado, fh, ensure_ascii=False)
        os.replace(self.ruta_estado + ".tmp", self.ruta_estado)
        self._dashboard()

    def _evento(self, tipo, detalle):
        registro = {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "ciclo": self.estado["ciclo"], "evento": tipo,
                    "detalle": detalle, "identidad": self.estado["identidad"]}
        with open(self.ruta_eventos, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(registro, ensure_ascii=False) + "\n")

    def _dashboard(self):
        from .dashboard import render
        render(self.ruta_dashboard, {
            "espora_a": self.estado["identidad"] or "sin identidad",
            "modo_a": "operativa" if self.estado["corriendo"] else "detenida",
            "espora_b": self.estado["identidad"] or "-",
            "modo_b": "espora unica",
            "actualizaciones_a": self.estado["actualizaciones"],
            "actualizaciones_b": 0,
            "acciones_a": self.estado["acciones"],
            "ciclo": self.estado["ciclo"],
            "mejora": self._mejora_texto(),
            "capacidad": "politicas conservadas: %d" % self.estado["politica_activa"],
        }, self._eventos_recientes())

    def _eventos_recientes(self):
        salida = []
        if os.path.exists(self.ruta_eventos):
            with open(self.ruta_eventos, "r", encoding="utf-8") as fh:
                for linea in fh.readlines()[-20:]:
                    try:
                        salida.append(json.loads(linea))
                    except Exception:  # noqa: BLE001
                        continue
        return salida

    def _mejora_texto(self):
        eq = self.estado.get("equidad", 10000.0)
        return "%+.4f" % (eq - self.estado["equidad_inicial"])

    # ------------------------------------------------------------------ ciclo
    def _nuevo_episodio(self):
        self.estado["episodios"] += 1
        self.estado["familia"] = FAMILIAS_OPERATIVAS[self.estado["episodios"] % len(FAMILIAS_OPERATIVAS)]
        self.estado["semilla_episodio"] = 1 + (self.estado["episodios"] % 200)
        self.estado["acciones_episodio"] = []
        self.env = EntornoEspora(self.estado["familia"], self.estado["semilla_episodio"])

    def paso(self):
        if self.env.game.done:
            self._evento("episodio_completado",
                         "familia=%s seed=%s equidad=%.4f" % (
                             self.estado["familia"], self.estado["semilla_episodio"],
                             self.env.game.equity()))
            self._nuevo_episodio()
        estado, legales = self.env.percibir()
        accion, motivo = self.espora.decidir(estado, legales)
        accion_previa = accion
        try:
            siguiente, legales2, recompensa, terminado = self.env.actuar(accion)
            self.estado["acciones_episodio"].append(accion)
            antes = self.espora.actualizaciones
            self.espora.aprender(estado, accion, recompensa, siguiente, legales2, terminado)
            self.estado["actualizaciones"] = self.espora.actualizaciones
            if self.espora.actualizaciones == antes:
                pass
            self.estado["acciones"] += 1
            self.estado["ciclo"] += 1
            self.estado["ultimo_ciclo_ts"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            self._evento("ciclo", {"estado": estado, "accion": accion,
                                   "motivo": motivo, "recompensa": round(float(recompensa), 6),
                                   "equidad": round(self.env.game.equity(), 4)})
        except Exception as error:  # noqa: BLE001
            self.estado["errores"] += 1
            self.estado["fallos_accion"] += 1
            self._evento("error", {"accion": accion_previa, "error": str(error)})
        if self.estado["ciclo"] % 50 == 0:
            self._guardar(corriendo=True)

    def correr(self, ciclos=None, segundos=None, pausa=0.0):
        self.estado["corriendo"] = True
        self.estado["arranque"] = self.estado.get("arranque") or time.strftime(
            "%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        inicio = time.time()
        while True:
            if os.path.exists(os.path.join(self.salida, "STOP")):
                self.estado["corriendo"] = False
                self._guardar(corriendo=False, motivo="STOP")
                self._evento("detenida", "archivo STOP")
                return {"motivo": "STOP", "ciclos": self.estado["ciclo"]}
            if ciclos is not None and self.estado["ciclo"] >= ciclos:
                self._guardar(corriendo=False, motivo="ciclos")
                return {"motivo": "ciclos", "ciclos": self.estado["ciclo"]}
            if segundos is not None and time.time() - inicio >= segundos:
                self._guardar(corriendo=False, motivo="tiempo")
                return {"motivo": "tiempo", "ciclos": self.estado["ciclo"]}
            self.paso()
            if pausa:
                time.sleep(pausa)

    def detener(self):
        self._guardar(corriendo=False, motivo="detenida_ordenada")
        self._evento("detenida", "ordenada")

    def reanudar(self):
        self._reanudar_entorno()
        self._evento("reanudada", "ciclo=%d" % self.estado["ciclo"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--ciclos", type=int, default=None)
    parser.add_argument("--segundos", type=float, default=None)
    parser.add_argument("--salida", default=".runs/operativa")
    parser.add_argument("--pausa", type=float, default=0.0)
    args = parser.parse_args()
    op = EsporaOperativa(args.salida)
    r = op.correr(args.ciclos, args.segundos, args.pausa)
    print(json.dumps({"resultado": r, "estado": {k: op.estado[k] for k in
          ("identidad", "ciclo", "acciones", "actualizaciones", "errores",
           "equidad", "episodios", "corriendo", "motivo_parada")}},
          ensure_ascii=False, indent=2))
