"""Espora exploradora en un habitat externo: aprende, persiste y se reconecta."""

import argparse
import json
import os
import statistics
import time

from .dashboard import render
from .gym_adapter import GymHabitat, discretizar

MISION = "mantener el equilibrio el mayor tiempo posible descubriendo acciones utiles"


class Explorador:
    def __init__(self, salida=".runs/externo", semilla=7, deps=".deps",
                 env_id="CartPole-v1"):
        self.salida = salida
        os.makedirs(salida, exist_ok=True)
        self.ruta_estado = os.path.join(salida, "estado.json")
        self.ruta_eventos = os.path.join(salida, "eventos.jsonl")
        self.ruta_dashboard = os.path.join(salida, "tablero.html")
        self.ruta_q = os.path.join(salida, "espora.json")
        self.estado = self._cargar_estado()
        self.q = self._cargar_q()
        self.identidad = self.estado.get("identidad") or "espora-ext-%d" % (
            int(time.time() * 1000) % 1000000)
        self.estado["identidad"] = self.identidad
        self.habitat = GymHabitat(env_id, deps, semilla)
        self.acciones = {}
        self.retornos = []
        self.epsilon = max(0.05, 0.9 * (0.99 ** self.estado.get("episodios", 0)))
        self._reconectar()

    def _cargar_estado(self):
        base = {"identidad": None, "mision": MISION, "episodios": 0, "pasos": 0,
                "retorno_actual": 0.0, "mejor_retorno": 0.0, "errores": 0,
                "ultimo_episodio": None, "descubrimientos": {},
                "corriendo": False, "conectado": False, "habitat": ""}
        if os.path.exists(self.ruta_estado):
            with open(self.ruta_estado, "r", encoding="utf-8") as fh:
                base.update(json.load(fh))
        return base

    def _cargar_q(self):
        if os.path.exists(self.ruta_q):
            with open(self.ruta_q, "r", encoding="utf-8") as fh:
                cargado = json.load(fh).get("q", {})
            return {k: {int(a): float(v) for a, v in fila.items()}
                    for k, fila in cargado.items()}
        return {}

    def _guardar_q(self):
        with open(self.ruta_q + ".tmp", "w", encoding="utf-8") as fh:
            json.dump({"identidad": self.identidad, "q": self.q}, fh)
        os.replace(self.ruta_q + ".tmp", self.ruta_q)

    def _reconectar(self):
        self.habitat = GymHabitat(self.habitat.env_id, ".deps", 7)
        self.estado["conectado"] = True
        self.estado["habitat"] = self.habitat.info()["env"]
        self._evento("reconectado", "habitat=%s" % self.estado["habitat"])

    def _fila(self, clave):
        fila = self.q.setdefault(str(clave), {0: 0.0, 1: 0.0})
        fila.setdefault(0, 0.0); fila.setdefault(1, 0.0)
        return fila

    def _decidir(self, obs):
        clave = discretizar(obs)
        fila = self._fila(clave)
        if __import__("random").random() < self.epsilon:
            return 0 if __import__("random").random() < 0.5 else 1, "explorar"
        return max((0, 1), key=lambda a: (fila[a], a)), "explotar"

    def _aprender(self, obs, accion, recompensa, obs2, terminado):
        fila = self._fila(discretizar(obs))
        objetivo = recompensa
        if not terminado:
            objetivo += 0.99 * max(self._fila(discretizar(obs2)).values())
        fila[accion] += 0.10 * (objetivo - fila[accion])

    def _evento(self, tipo, detalle):
        with open(self.ruta_eventos, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                 "episodio": self.estado["episodios"],
                                 "tipo": tipo, "detalle": detalle,
                                 "identidad": self.identidad},
                                ensure_ascii=False) + "\n")

    def episodio(self, semilla=None, aprender=True, epsilon=0.0):
        obs = self.habitat.reiniciar(semilla if semilla is not None else self.habitat.semilla)
        retorno, pasos = 0.0, 0
        while True:
            accion, motivo = self._decidir(obs) if aprender else (self._politica(obs), "explotar")
            obs2, recompensa, terminado = self.habitat.actuar(accion)
            if aprender:
                self._aprender(obs, accion, recompensa, obs2, terminado)
            self.acciones[accion] = self.acciones.get(accion, 0) + 1
            retorno += recompensa
            pasos += 1
            obs = obs2
            if terminado:
                break
        return {"retorno": retorno, "pasos": pasos, "semilla": self.habitat.semilla}

    def _politica(self, obs):
        # lectura pura: evaluar no debe crear ni modificar estados Q
        fila = self.q.get(str(discretizar(obs)), {})
        return max((0, 1), key=lambda a: (fila.get(a, 0.0), a))

    def evaluar(self, semillas, aprender=False):
        retornos = []
        modo = self.epsilon
        self.epsilon = 0.0
        for semilla in semillas:
            r = self.episodio(semilla=semilla, aprender=aprender)
            retornos.append(r["retorno"])
        self.epsilon = modo
        return retornos

    def _dashboard(self):
        render(self.ruta_dashboard, {
            "conectado": self.estado["conectado"], "habitat": self.estado["habitat"],
            "identidad": self.identidad, "mision": self.estado["mision"],
            "episodios": self.estado["episodios"], "pasos": self.estado["pasos"],
            "retorno": self.estado["retorno_actual"],
            "mejor": self.estado["mejor_retorno"], "epsilon": self.epsilon,
            "estados_q": len(self.q), "acciones": self.acciones,
            "errores": self.estado["errores"],
            "historial": self.retornos[-20:],
        }, self._eventos())

    def _eventos(self):
        salida = []
        if os.path.exists(self.ruta_eventos):
            with open(self.ruta_eventos, "r", encoding="utf-8") as fh:
                for linea in fh.readlines()[-12:]:
                    try:
                        salida.append(json.loads(linea))
                    except Exception:  # noqa: BLE001
                        continue
        return salida

    def correr(self, episodios=300, semillas_eval=20, pausa=0.0):
        self.estado["corriendo"] = True
        self._evento("inicio", "episodios=%d" % episodios)
        for i in range(episodios):
            if os.path.exists(os.path.join(self.salida, "STOP")):
                break
            try:
                r = self.episodio(aprender=True)
            except Exception as error:  # noqa: BLE001
                self.estado["errores"] += 1
                self._evento("error", str(error))
                self._reconectar()
                continue
            self.estado["episodios"] += 1
            self.estado["pasos"] += r["pasos"]
            self.retornos.append(r["retorno"])
            self.estado["retorno_actual"] = r["retorno"]
            self.estado["mejor_retorno"] = max(self.estado["mejor_retorno"], r["retorno"])
            self.estado["descubrimientos"] = {
                "retorno_medio_ultimos_20": round(statistics.mean(self.retornos[-20:]), 3)}
            if i % 5 == 0:
                self._guardar()
            if pausa:
                time.sleep(pausa)
        self.estado["corriendo"] = False
        self._guardar()
        eval_semillas = list(range(1000, 1000 + semillas_eval))
        aprendido = self.evaluar(eval_semillas, aprender=False)
        control = Explorador(self.salida + "-control", semilla=99)
        control.epsilon = 0.0
        base = control.evaluar(eval_semillas, aprender=False)
        resultado = {"identidad": self.identidad, "episodios": self.estado["episodios"],
                     "pasos": self.estado["pasos"], "estados_q": len(self.q),
                     "retorno_medio_ultimos_20": self.estado["descubrimientos"].get(
                         "retorno_medio_ultimos_20"),
                     "eval_aprendido": round(statistics.mean(aprendido), 3),
                     "eval_control_congelado": round(statistics.mean(base), 3),
                     "mejora": round(statistics.mean(aprendido) - statistics.mean(base), 3),
                     "semillas_eval": len(eval_semillas), "acciones": self.acciones,
                     "errores": self.estado["errores"]}
        with open(os.path.join(self.salida, "resultado.json"), "w", encoding="utf-8") as fh:
            json.dump(resultado, fh, indent=2, ensure_ascii=False)
        self._dashboard()
        print(json.dumps(resultado, ensure_ascii=False, indent=2), flush=True)
        return resultado

    def _guardar(self):
        self.estado["conectado"] = True
        with open(self.ruta_estado + ".tmp", "w", encoding="utf-8") as fh:
            json.dump(self.estado, fh, ensure_ascii=False)
        os.replace(self.ruta_estado + ".tmp", self.ruta_estado)
        self._guardar_q()
        self._dashboard()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--episodios", type=int, default=300)
    parser.add_argument("--eval-semillas", type=int, default=20)
    parser.add_argument("--salida", default=".runs/externo")
    args = parser.parse_args()
    Explorador(args.salida).correr(args.episodios, args.eval_semillas)
