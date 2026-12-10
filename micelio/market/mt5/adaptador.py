"""Adaptador MetaTrader 5 de solo lectura. Sin órdenes en la Entrega 1."""

import os
import sys


class ErrorMT5(RuntimeError):
    pass


_MODOS = {0: "DEMO", 1: "REAL", 2: "CONCURSO"}


class AdaptadorMT5:
    def __init__(self, ruta_terminal=None, modulo=None, deps=None):
        self.ruta_terminal = ruta_terminal
        self._modulo = modulo
        self.deps = deps
        self._conectado = False

    def _cargar(self):
        if self._modulo is not None:
            return self._modulo
        if self.deps and self.deps not in sys.path:
            sys.path.insert(0, self.deps)
        try:
            import MetaTrader5 as mt5  # noqa: PLC0415
        except Exception as error:  # noqa: BLE001
            raise ErrorMT5("paquete MetaTrader5 no disponible: %s; instalar con "
                           "pip install MetaTrader5" % error)
        self._modulo = mt5
        return mt5

    def conectar(self):
        mt5 = self._cargar()
        try:
            ok = mt5.initialize(self.ruta_terminal) if self.ruta_terminal else mt5.initialize()
        except Exception as error:  # noqa: BLE001
            raise ErrorMT5("initialize lanzó excepción: %s" % error)
        if not ok:
            raise ErrorMT5("initialize falló (IPC/terminal): %s" % (mt5.last_error(),))
        self._conectado = True
        return True

    def _requiere(self):
        if not self._conectado:
            raise ErrorMT5("adaptador no conectado; llamar conectar() primero")
        return self._cargar()

    def terminal(self):
        mt5 = self._requiere()
        t = mt5.terminal_info()
        if t is None:
            raise ErrorMT5("terminal_info() devolvió None: %s" % (mt5.last_error(),))
        from .contratos import TerminalInfo
        return TerminalInfo(t.name, int(t.build), bool(t.connected),
                            getattr(t, "path", ""), bool(getattr(t, "trade_allowed", False)))

    def cuenta(self):
        mt5 = self._requiere()
        a = mt5.account_info()
        if a is None:
            raise ErrorMT5("sin cuenta conectada: %s" % (mt5.last_error(),))
        from .contratos import CuentaInfo
        return CuentaInfo(int(a.login), str(a.server), _MODOS.get(int(a.trade_mode), "DESCONOCIDO"),
                          float(a.balance), str(a.currency), int(a.leverage))

    def simbolos(self):
        mt5 = self._requiere()
        lista = mt5.symbols_get() or []
        from .contratos import SimboloInfo
        return [SimboloInfo(s.name, str(getattr(s, "description", "")), int(s.digits),
                            float(s.spread), bool(s.visible)) for s in lista]

    def tick(self, simbolo):
        mt5 = self._requiere()
        t = mt5.symbol_info_tick(simbolo)
        if t is None:
            raise ErrorMT5("sin tick para %s: %s" % (simbolo, mt5.last_error()))
        from .contratos import Tick
        return Tick(simbolo, float(t.time), float(t.bid), float(t.ask))

    def barras(self, simbolo, timeframe=None, cantidad=100):
        mt5 = self._requiere()
        tf = timeframe if timeframe is not None else mt5.TIMEFRAME_M1
        r = mt5.copy_rates_from_pos(simbolo, tf, 0, int(cantidad))
        if r is None:
            raise ErrorMT5("sin barras para %s: %s" % (simbolo, mt5.last_error()))
        return [{"ts": float(x["time"]), "open": float(x["open"]), "high": float(x["high"]),
                 "low": float(x["low"]), "close": float(x["close"]),
                 "volume": float(x["tick_volume"])} for x in r]

    def enviar_orden(self, *args, **kwargs):
        raise PermissionError("Entrega 1 es solo lectura: no se envían órdenes")

    def desconectar(self):
        if self._conectado and self._modulo is not None:
            try:
                self._modulo.shutdown()
            finally:
                self._conectado = False

    def estado_sanitizado(self):
        datos = {"conectado": self._conectado, "ruta_terminal": self.ruta_terminal}
        try:
            datos["terminal"] = self.terminal().__dict__
        except Exception as error:  # noqa: BLE001
            datos["error_terminal"] = str(error)
        try:
            datos["cuenta"] = self.cuenta().__dict__
        except Exception as error:  # noqa: BLE001
            datos["error_cuenta"] = str(error)
        return datos
