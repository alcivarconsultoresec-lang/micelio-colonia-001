"""Adaptador reemplazable para habitats Gymnasium (externo, sin claves)."""

import sys


class GymHabitat:
    def __init__(self, env_id="CartPole-v1", deps=".deps", semilla=7):
        if deps and deps not in sys.path:
            sys.path.insert(0, deps)
        import gymnasium as gym
        self.gym = gym
        self.env_id = env_id
        self.env = gym.make(env_id)
        self.acciones = list(range(self.env.action_space.n))
        self.obs = None
        self.semilla = semilla
        self.pasos = 0
        self.reiniciar(semilla)

    def reiniciar(self, semilla=None):
        self.semilla = semilla if semilla is not None else self.semilla
        self.obs, _ = self.env.reset(seed=self.semilla)
        self.pasos = 0
        return tuple(float(x) for x in self.obs)

    def actuar(self, accion):
        obs, recompensa, terminado, truncado, _ = self.env.step(int(accion))
        self.obs = obs
        self.pasos += 1
        return (tuple(float(x) for x in obs), float(recompensa),
                bool(terminado or truncado))

    def observar(self):
        return tuple(float(x) for x in self.obs) if self.obs is not None else None

    def cerrar(self):
        self.env.close()

    def info(self):
        return {"habitat": "gymnasium", "env": self.env_id,
                "acciones": self.acciones, "semilla": self.semilla,
                "pasos": self.pasos}


def discretizar(obs):
    """CartPole: posicion, velocidad, angulo, velocidad angular en buckets."""
    pos, vel, ang, avel = obs
    def b(valor, cortes):
        for i, corte in enumerate(cortes):
            if valor < corte:
                return i
        return len(cortes)
    return (b(pos, (-2.4, -1.2, 0.0, 1.2, 2.4)),
            b(vel, (-1.5, 0.0, 1.5)),
            b(ang, (-0.2, -0.05, 0.05, 0.2)),
            b(avel, (-1.5, 0.0, 1.5)))
