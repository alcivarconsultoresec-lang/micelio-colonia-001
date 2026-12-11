"""Espora con identidad, memoria de experiencias y Q-learning verificable."""

import json
import os
import random
import time
import uuid


class Espora:
    def __init__(self, identidad=None, semilla=7, alfa=0.15, gamma=0.95,
                 epsilon=0.20, aprendizaje=True):
        self.identidad = identidad or "espora-%s" % uuid.uuid4().hex[:12]
        self.alfa = alfa
        self.gamma = gamma
        self.epsilon = epsilon
        self.aprendizaje = bool(aprendizaje)
        self.rng = random.Random(semilla)
        self.q = {}
        self.actualizaciones = 0
        self.experiencias = 0
        self.historial = []
        self.creada = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    def _fila(self, estado, legales):
        fila = self.q.setdefault(estado, {})
        for a in legales:
            fila.setdefault(a, 0.0)
        return fila

    def decidir(self, estado, legales):
        fila = self._fila(estado, legales)
        if self.rng.random() < self.epsilon:
            return self.rng.choice(list(legales)), "exploracion"
        return max(legales, key=lambda a: (fila[a], a)), "explotacion"

    def aprender(self, estado, accion, recompensa, siguiente, legales2, terminado):
        self.experiencias += 1
        if not self.aprendizaje:
            self.historial.append({"tipo": "congelada", "estado": estado,
                                   "accion": accion, "recompensa": recompensa})
            self.historial = self.historial[-500:]
            return None
        fila = self._fila(estado, [accion])
        antes = fila[accion]
        objetivo = float(recompensa)
        if not terminado and siguiente is not None:
            fila2 = self._fila(siguiente, legales2)
            objetivo += self.gamma * max(fila2[a] for a in legales2)
        fila[accion] += self.alfa * (objetivo - fila[accion])
        self.actualizaciones += 1
        self.historial.append({"tipo": "actualizacion", "estado": estado,
                               "accion": accion, "antes": round(antes, 8),
                               "despues": round(fila[accion], 8),
                               "recompensa": round(float(recompensa), 8)})
        self.historial = self.historial[-500:]
        return fila[accion]

    def estado_persistible(self):
        return {"identidad": self.identidad, "creada": self.creada,
                "alfa": self.alfa, "gamma": self.gamma, "epsilon": self.epsilon,
                "aprendizaje": self.aprendizaje, "actualizaciones": self.actualizaciones,
                "experiencias": self.experiencias, "q": self.q,
                "historial": self.historial[-50:]}

    def guardar(self, ruta):
        os.makedirs(os.path.dirname(ruta) or ".", exist_ok=True)
        with open(ruta + ".tmp", "w", encoding="utf-8") as fh:
            json.dump(self.estado_persistible(), fh)
        os.replace(ruta + ".tmp", ruta)

    @classmethod
    def cargar(cls, ruta, semilla=7):
        with open(ruta, "r", encoding="utf-8") as fh:
            d = json.load(fh)
        e = cls(d["identidad"], semilla, d["alfa"], d["gamma"], d["epsilon"], d["aprendizaje"])
        e.q = {k: dict(v) for k, v in d["q"].items()}
        e.actualizaciones = d["actualizaciones"]
        e.experiencias = d["experiencias"]
        e.historial = d.get("historial", [])
        e.creada = d.get("creada", e.creada)
        return e
