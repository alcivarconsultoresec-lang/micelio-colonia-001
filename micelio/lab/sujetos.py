"""Registro de sujetos experimentales y adaptador GAME-001."""

import json
import random

from ..game001.environment import Game001
from ..game001.escenarios import FAMILIAS, generar
from ..game001.providers import BarProvider
from ..game001.qlearning import AgenteQ
from .perturbaciones import aplicar


SUJETOS = {}


def registrar(nombre, clase):
    SUJETOS[nombre] = clase
    return clase


class Sujeto:
    nombre = "base"
    version = 1


class Game001Sujeto(Sujeto):
    nombre = "game001"
    version = 2

    def familias(self):
        return list(FAMILIAS)

    def barajar_familias(self):
        return list(FAMILIAS)

    def entrenar(self, episodios, semilla, perturbacion="ninguna"):
        agente = AgenteQ(semilla=semilla)
        for i in range(1, episodios + 1):
            familia = self.familias()[(i + semilla) % len(self.familias())]
            self._episodio(agente, familia, 1 + (i % 200), aprender=True,
                           perturbacion=perturbacion)
        return agente

    def _episodio(self, agente, familia, seed, aprender=True, perturbacion="ninguna"):
        esc = generar(familia, seed)
        barras = aplicar(esc["bars"], perturbacion, seed) if perturbacion != "ninguna" else esc["bars"]
        game = Game001(provider=BarProvider(barras), episode_length=240,
                       window=8, fee=esc["fee"])
        obs = game.reset(seed=seed)
        while not game.done:
            accion = agente.elegir(obs, tuple(obs["actions"]))
            obs2, recompensa, done, _ = game.step(accion)
            if aprender:
                agente.aprender(obs, accion, recompensa, obs2,
                                tuple(obs2["actions"]), done)
            obs = obs2
        return {"equidad": game.equity(), "operaciones": len(game.closed_trades)}

    def evaluar(self, agente, familia, seed, estrategia, perturbacion="ninguna",
                objetivo_ops=None):
        esc = generar(familia, seed)
        barras = aplicar(esc["bars"], perturbacion, seed) if perturbacion != "ninguna" else esc["bars"]
        game = Game001(provider=BarProvider(barras), episode_length=240,
                       window=8, fee=esc["fee"])
        obs = game.reset(seed=seed)
        rng = random.Random(seed)
        abiertas = 0
        while not game.done:
            if estrategia == "agente":
                accion = agente.elegir(obs, tuple(obs["actions"]))
            elif estrategia == "aleatorio":
                accion = rng.choice(list(obs["actions"]))
            elif estrategia == "wait":
                accion = "WAIT"
            elif estrategia == "frecuencia_igualada":
                restantes = (objetivo_ops or 0) - abiertas
                pasos = game.end - game.index
                if obs["position"] is not None:
                    accion = "CLOSE"
                elif restantes > 0 and pasos > 1 and rng.random() < restantes / max(1, pasos):
                    opciones = [a for a in ("OPEN_LONG", "OPEN_SHORT") if a in obs["actions"]]
                    accion = rng.choice(opciones) if opciones else "WAIT"
                else:
                    accion = "WAIT"
            elif estrategia == "impulso":
                if obs["position"] is not None:
                    accion = "CLOSE"
                else:
                    cierres = [b["close"] for b in obs["bars"][-4:]]
                    accion = ("OPEN_LONG" if cierres[-1] > cierres[0] else
                              ("OPEN_SHORT" if cierres[-1] < cierres[0] else "WAIT"))
                if accion not in obs["actions"]:
                    accion = "WAIT"
            else:
                raise ValueError("estrategia desconocida: %s" % estrategia)
            if accion in ("OPEN_LONG", "OPEN_SHORT"):
                abiertas += 1
            obs, _, done, _ = game.step(accion)
        return {"equidad": game.equity(), "operaciones": len(game.closed_trades)}



SUJETOS["game001"] = Game001Sujeto

