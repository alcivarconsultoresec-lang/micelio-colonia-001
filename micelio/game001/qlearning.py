"""Tabular Q-learning agent with legal-action masking. No network, no LLM."""

import json
import os
import random

from .features import estado


class AgenteQ:
    def __init__(self, alfa=0.15, gamma=0.95, epsilon=0.20, semilla=7):
        self.alfa = float(alfa)
        self.gamma = float(gamma)
        self.epsilon = float(epsilon)
        self.rng = random.Random(semilla)
        self.q = {}

    def _fila(self, clave, acciones):
        fila = self.q.setdefault(clave, {})
        for accion in acciones:
            fila.setdefault(accion, 0.0)
        return fila

    def elegir(self, observacion, acciones_legales):
        clave = estado(observacion)
        fila = self._fila(clave, acciones_legales)
        if self.rng.random() < self.epsilon:
            return self.rng.choice(list(acciones_legales))
        return max(acciones_legales, key=lambda a: (fila[a], a))

    def aprender(self, observacion, accion, recompensa, siguiente, acciones_legales, terminado):
        clave = estado(observacion)
        fila = self._fila(clave, list(acciones_legales) + [accion])
        objetivo = float(recompensa)
        if not terminado and siguiente is not None:
            clave2 = estado(siguiente)
            valores = [self._fila(clave2, acciones_legales)[a] for a in acciones_legales]
            objetivo += self.gamma * max(valores)
        fila[accion] += self.alfa * (objetivo - fila[accion])
        return fila[accion]

    def guardar(self, ruta):
        os.makedirs(os.path.dirname(ruta) or ".", exist_ok=True)
        with open(ruta + ".tmp", "w", encoding="utf-8") as fh:
            json.dump({"q": self.q, "alfa": self.alfa, "gamma": self.gamma,
                       "epsilon": self.epsilon}, fh)
        os.replace(ruta + ".tmp", ruta)

    @classmethod
    def cargar(cls, ruta, semilla=7):
        with open(ruta, "r", encoding="utf-8") as fh:
            datos = json.load(fh)
        agente = cls(datos["alfa"], datos["gamma"], datos["epsilon"], semilla)
        agente.q = {k: dict(v) for k, v in datos["q"].items()}
        return agente
