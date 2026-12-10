"""Adaptador MetaTrader 5 de solo lectura (Entrega 1)."""

from .contratos import CuentaInfo, SimboloInfo, TerminalInfo, Tick
from .adaptador import AdaptadorMT5, ErrorMT5
from .mock import ProveedorMock

__all__ = ["AdaptadorMT5", "ErrorMT5", "ProveedorMock", "TerminalInfo",
           "CuentaInfo", "SimboloInfo", "Tick"]
