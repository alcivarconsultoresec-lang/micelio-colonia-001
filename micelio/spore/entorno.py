"""Entorno interactivo GAME-001 adaptado a la espora."""

from ..game001.environment import Game001
from ..game001.escenarios import FAMILIAS, generar
from ..game001.features import estado as estado_discreto
from ..game001.providers import BarProvider


class EntornoEspora:
    def __init__(self, familia="lateral", seed=1):
        self.familia = familia
        self.seed = seed
        self._crear()

    def _crear(self):
        esc = generar(self.familia, self.seed)
        self.game = Game001(provider=BarProvider(esc["bars"]), episode_length=240,
                            window=8, fee=esc["fee"])
        self.obs = self.game.reset(seed=self.seed)

    def percibir(self):
        return estado_discreto(self.obs), tuple(self.obs["actions"])

    def actuar(self, accion):
        obs2, recompensa, done, _ = self.game.step(accion)
        self.obs = obs2
        siguiente = estado_discreto(obs2)
        legales2 = tuple(obs2["actions"])
        return siguiente, legales2, recompensa, done

    def resultado(self):
        return {"equidad": self.game.equity(), "operaciones": len(self.game.closed_trades)}


FAMILIAS_ENTORNO = list(FAMILIAS)
