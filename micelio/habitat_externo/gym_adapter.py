"""Adaptador reemplazable para habitats Gymnasium (externo, sin claves)."""

import json
import sys
import uuid
from datetime import datetime, timezone

from .contrato import (
    ActionReceipt,
    ActionRequest,
    Consequence,
    HabitatAdapter,
    HabitatManifest,
    Observation,
)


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


class GymnasiumHabitatAdapter(HabitatAdapter):
    """Expone GymHabitat mediante el contrato neutral de MICELIO.

    Conserva ``GymHabitat`` para los agentes antiguos. Este adaptador solo
    traduce el entorno; no introduce política, memoria ni selección de esporas.
    """

    def __init__(self, env_id="CartPole-v1", deps=".deps", semilla=7):
        self.environment = GymHabitat(env_id, deps, semilla)
        self._secuencia = 0
        self._contexto_id = None
        self._ultima_observacion = None
        self._resultados = {}
        self._recibos = {}
        self._firmas_solicitud = {}

    def descubrir(self):
        space = self.environment.env.observation_space
        max_steps = getattr(getattr(self.environment.env, "spec", None),
                            "max_episode_steps", None)
        return HabitatManifest(
            id="gymnasium:%s" % self.environment.env_id,
            nombre="Gymnasium / %s" % self.environment.env_id,
            version="1",
            observaciones={"tipo": type(space).__name__,
                           "forma": list(getattr(space, "shape", ())),
                           "dtype": str(getattr(space, "dtype", "desconocido"))},
            acciones=({"nombre": "step", "parametros": {
                "accion": {"tipo": "integer",
                           "valores": [int(a) for a in self.environment.acciones]}
            }},),
            modos=("observe", "simulate"),
            capacidades=("observacion", "acciones_discretas", "recompensa_inmediata"),
            limites={"max_pasos_por_episodio": max_steps},
            persistencia_externa=False,
        )

    def iniciar(self, semilla=None):
        """Inicia un episodio; el estado aprendido vive fuera del adaptador."""
        vector = self.environment.reiniciar(semilla)
        seed = self.environment.semilla
        self._contexto_id = "%s:%s" % (self.environment.env_id, uuid.uuid4().hex)
        self._secuencia = 0
        self._resultados.clear()
        self._recibos.clear()
        self._firmas_solicitud.clear()
        return self._nueva_observacion(vector, seed)

    def observar(self):
        if self._contexto_id is None:
            return self.iniciar()
        return self._nueva_observacion(self.environment.observar(),
                                       self.environment.semilla)

    def _nueva_observacion(self, vector, semilla):
        self._secuencia += 1
        observacion = Observation(
            habitat_id="gymnasium:%s" % self.environment.env_id,
            contexto_id=self._contexto_id,
            observacion_id="%s:%d" % (self._contexto_id, self._secuencia),
            secuencia=self._secuencia,
            momento=datetime.now(timezone.utc).isoformat(),
            valores={"vector": vector},
            procedencia="Gymnasium %s" % self.environment.env_id,
            calidad={"semilla": semilla},
        )
        self._ultima_observacion = observacion
        return observacion

    def acciones_disponibles(self, observacion):
        if (observacion.contexto_id != self._contexto_id
                or self._ultima_observacion is None
                or observacion.observacion_id != self._ultima_observacion.observacion_id):
            return ()
        return tuple({"nombre": "step", "parametros": {"accion": int(a)}}
                     for a in self.environment.acciones)

    def actuar(self, solicitud: ActionRequest):
        anterior = self._recibos.get(solicitud.id)
        if anterior is not None:
            firma = self._firma(solicitud)
            if self._firmas_solicitud[solicitud.id] == firma:
                return anterior
            return ActionReceipt(
                solicitud.id, False, "conflicto_idempotencia",
                solicitud.observacion_id,
                detalle="el mismo ID se reutilizó con otra solicitud",
            )
        if (self._ultima_observacion is None
                or solicitud.observacion_id != self._ultima_observacion.observacion_id):
            return self._rechazar(solicitud, "observación ausente o desactualizada")
        if solicitud.nombre != "step":
            return self._rechazar(solicitud, "acción desconocida")
        try:
            accion = int(solicitud.parametros["accion"])
        except (KeyError, TypeError, ValueError):
            return self._rechazar(solicitud, "falta un índice de acción entero")
        if accion not in self.environment.acciones:
            return self._rechazar(solicitud, "acción fuera del espacio declarado")

        vector, recompensa, terminal = self.environment.actuar(accion)
        siguiente = self.observar()
        self._resultados[solicitud.id] = Consequence(
            action_id=solicitud.id,
            observacion_origen_id=solicitud.observacion_id,
            estado="confirmada",
            observacion=siguiente,
            recompensa=recompensa,
            terminal=terminal,
            metricas={"pasos": self.environment.pasos},
            procedencia="Gymnasium %s" % self.environment.env_id,
        )
        recibo = ActionReceipt(solicitud.id, True, "completada",
                              solicitud.observacion_id,
                              referencia_externa=str(self.environment.pasos))
        self._recibos[solicitud.id] = recibo
        self._firmas_solicitud[solicitud.id] = self._firma(solicitud)
        return recibo

    @staticmethod
    def _firma(solicitud):
        return json.dumps({"observacion_id": solicitud.observacion_id,
                           "nombre": solicitud.nombre,
                           "parametros": solicitud.parametros},
                          sort_keys=True, ensure_ascii=False, default=str)

    def _rechazar(self, solicitud, motivo):
        action_id = solicitud.id
        recibo = ActionReceipt(action_id, False, "rechazada",
                              solicitud.observacion_id, detalle=motivo)
        self._recibos[action_id] = recibo
        self._firmas_solicitud[action_id] = self._firma(solicitud)
        self._resultados[action_id] = Consequence(
            action_id=action_id,
            observacion_origen_id=solicitud.observacion_id,
            estado="rechazada", procedencia=motivo
        )
        return recibo

    def consecuencia(self, action_id):
        resultado = self._resultados.get(action_id)
        if resultado is None:
            return Consequence(
                action_id, "", "desconocida",
                procedencia="no hay una solicitud registrada con ese ID",
            )
        return resultado

    def cerrar(self):
        self.environment.cerrar()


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
