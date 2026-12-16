"""Contrato común para que el núcleo de MICELIO habite entornos distintos.

Un adaptador traduce el entorno; no contiene la identidad, política de
aprendizaje, memoria ni reproducción del organismo. Las consecuencias pueden
ser inmediatas (Gymnasium) o quedar pendientes (órdenes de mercado).
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from typing import Any, Mapping


VERSION_CONTRATO = "1.0"


@dataclass(frozen=True)
class HabitatManifest:
    """Descripción comprobable de un hábitat y sus límites declarados."""

    id: str
    nombre: str
    version: str
    observaciones: Mapping[str, Any]
    acciones: tuple[Mapping[str, Any], ...]
    modos: tuple[str, ...] = ("observe",)
    capacidades: tuple[str, ...] = ()
    limites: Mapping[str, Any] = field(default_factory=dict)
    persistencia_externa: bool = False
    contrato: str = VERSION_CONTRATO

    def a_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class Observation:
    """Lectura del hábitat con identidad de secuencia y procedencia."""

    habitat_id: str
    contexto_id: str
    observacion_id: str
    secuencia: int
    momento: str
    valores: Mapping[str, Any]
    procedencia: str
    calidad: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ActionRequest:
    """Intención ligada a la observación que motivó la decisión.

    El adaptador debe deduplicar ``id`` durante la sesión. Si las acciones
    pueden causar efectos externos, debe persistir el diario y reconciliarlo
    al reanudar antes de afirmar idempotencia tras reinicio.
    """

    id: str
    observacion_id: str
    nombre: str
    parametros: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ActionReceipt:
    """Acuse del entorno; aceptar una petición no significa que se ejecutó."""

    action_id: str
    aceptada: bool
    estado: str
    observacion_id: str
    referencia_externa: str | None = None
    detalle: str | None = None


@dataclass(frozen=True)
class Consequence:
    """Resultado confirmado que puede alimentar memoria y aprendizaje."""

    action_id: str
    observacion_origen_id: str
    estado: str
    observacion: Observation | None = None
    recompensa: float | None = None
    terminal: bool = False
    metricas: Mapping[str, Any] = field(default_factory=dict)
    procedencia: str = "habitat"


class HabitatAdapter(ABC):
    """Interfaz ambiental neutral respecto al dominio y al algoritmo."""

    @abstractmethod
    def descubrir(self) -> HabitatManifest:
        """Devuelve capacidades y límites observables, sin ejecutar acciones."""

    @abstractmethod
    def iniciar(self, semilla: int | None = None) -> Observation:
        """Entra o reanuda contexto; un adaptador episódico inicia un episodio."""

    @abstractmethod
    def observar(self) -> Observation:
        """Obtiene una lectura nueva y fechada del entorno."""

    @abstractmethod
    def acciones_disponibles(self, observacion: Observation) -> tuple[Mapping[str, Any], ...]:
        """Enumera acciones permitidas en el estado observado."""

    @abstractmethod
    def actuar(self, solicitud: ActionRequest) -> ActionReceipt:
        """Solicita una acción; el acuse no sustituye la confirmación."""

    @abstractmethod
    def consecuencia(self, action_id: str) -> Consequence:
        """Consulta el resultado confirmado o informa que sigue pendiente."""

    @abstractmethod
    def cerrar(self) -> None:
        """Libera recursos del entorno sin borrar el estado del organismo."""


def validar_descriptor(manifest: HabitatManifest) -> list[str]:
    """Comprueba coherencia estructural del manifiesto, sin fingir integración.

    Una lista vacía significa que el descriptor cumple la forma del contrato;
    no demuestra que observaciones o acciones funcionen en el entorno real.
    """
    errores = []
    if manifest.contrato != VERSION_CONTRATO:
        errores.append("versión de contrato incompatible")
    if not manifest.id.strip() or not manifest.nombre.strip():
        errores.append("faltan id o nombre del hábitat")
    if not manifest.observaciones:
        errores.append("no declara esquema de observación")
    if not manifest.acciones:
        errores.append("no declara acciones")
    if not manifest.modos or any(m not in {"observe", "simulate", "demo"} for m in manifest.modos):
        errores.append("modos vacíos o desconocidos")
    nombres = [str(a.get("nombre", "")).strip() for a in manifest.acciones]
    if any(not nombre for nombre in nombres):
        errores.append("hay acciones sin nombre")
    if len(nombres) != len(set(nombres)):
        errores.append("hay nombres de acción duplicados")
    return errores
