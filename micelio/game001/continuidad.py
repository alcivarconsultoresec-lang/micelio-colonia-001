"""Checkpoints locales de GAME-001: guardar y reanudar sin repetir pasos.

No requiere DeepSeek, red ni claves. Solo soporta episodios con BarProvider
reconstruible por semilla/config; otros proveedores deben declararse no
serializables.
"""

import json
import os


CAMPOS_CONFIG = ("seed", "episode_length", "window", "initial_cash", "fee")


def guardar(game, ruta):
    spec = getattr(game, "provider_spec", None) or {}
    if spec.get("tipo") != "barras_sinteticas":
        raise ValueError("checkpoint solo soporta proveedor de barras sinteticas; "
                         "proveedor no serializable: %r" % (spec.get("tipo"),))
    state = game.snapshot()
    datos = {"schema": 1, "provider": spec,
             "config": {k: getattr(game, k) for k in CAMPOS_CONFIG},
             "state": state}
    os.makedirs(os.path.dirname(ruta) or ".", exist_ok=True)
    with open(ruta + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(datos, fh, indent=2)
    os.replace(ruta + ".tmp", ruta)
    return ruta


def cargar(ruta, game_factory=None):
    with open(ruta, "r", encoding="utf-8") as fh:
        datos = json.load(fh)
    config = datos["config"]
    if game_factory is None:
        from .environment import Game001
        game = Game001(seed=config["seed"],
                       episode_length=config["episode_length"],
                       window=config["window"],
                       initial_cash=config["initial_cash"],
                       fee=config["fee"])
    else:
        game = game_factory(config)
    estado = datos["state"]
    game.index = int(estado["index"])
    game.end = int(estado["end"])
    game.done = bool(estado["done"])
    game.cash = float(estado["cash"])
    game.position = estado["position"]
    game.closed_trades = list(estado["closed_trades"])
    game.total_reward = float(estado["total_reward"])
    return game
