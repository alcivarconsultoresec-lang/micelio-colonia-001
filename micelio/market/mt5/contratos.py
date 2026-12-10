"""Contratos independientes del broker. Sin ejecución en esta entrega."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class TerminalInfo:
    nombre: str
    build: int
    conectado: bool
    ruta: str = ""
    permisos_trading: bool = False


@dataclass(frozen=True)
class CuentaInfo:
    login: int
    servidor: str
    modo: str  # DEMO / REAL / DESCONOCIDO
    balance: float
    moneda: str
    apalancamiento: int


@dataclass(frozen=True)
class SimboloInfo:
    nombre: str
    descripcion: str
    digitos: int
    spread: float
    visible: bool


@dataclass(frozen=True)
class Tick:
    simbolo: str
    ts: float
    bid: float
    ask: float


class ProveedorDatos(Protocol):
    def terminal(self) -> TerminalInfo: ...
    def cuenta(self) -> CuentaInfo: ...
    def simbolos(self) -> list[SimboloInfo]: ...
    def tick(self, simbolo: str) -> Tick: ...


class ProveedorEjecucion(Protocol):
    def enviar_orden(self, *args, **kwargs): ...
