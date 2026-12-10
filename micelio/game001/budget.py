"""Presupuesto externo: cortacircuitos con reserva atomica y persistencia.

B1: recarga el gasto persistido al construir con ruta.
B2: rechaza importes no finitos o negativos.
B3: reservar/liquidar con identificador; doble autorizacion imposible sin saldo.
No contiene ni imprime claves.
"""

import json
import math
import os
import time
import uuid


def _numero(valor, nombre, permitir_none=False):
    if valor is None and permitir_none:
        return None
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        raise ValueError("%s debe ser numerico" % nombre)
    valor = float(valor)
    if not math.isfinite(valor):
        raise ValueError("%s debe ser finito" % nombre)
    if valor < 0:
        raise ValueError("%s no puede ser negativo" % nombre)
    return valor


class Presupuesto:
    def __init__(self, saldo=None, reserva=0.0, max_por_llamada=None,
                 max_por_sesion=None, ruta=None):
        self.saldo = _numero(saldo, "saldo", permitir_none=True)
        self.reserva = _numero(reserva, "reserva")
        self.max_por_llamada = _numero(max_por_llamada, "max_por_llamada", permitir_none=True)
        self.max_por_sesion = _numero(max_por_sesion, "max_por_sesion", permitir_none=True)
        self.gastado_sesion = 0.0
        self.llamadas = []
        self.reservas = {}
        self.ruta = ruta
        if ruta and os.path.exists(ruta):
            self._cargar_persistido()

    def _cargar_persistido(self):
        with open(self.ruta, "r", encoding="utf-8") as fh:
            datos = json.load(fh)
        self.gastado_sesion = float(datos.get("gastado_sesion", 0.0))
        self.llamadas = list(datos.get("llamadas", []))
        self.reservas = dict(datos.get("reservas", {}))
        if self.saldo is None and datos.get("saldo") is not None:
            self.saldo = float(datos["saldo"])

    def disponible(self):
        if self.saldo is None:
            return None
        return max(0.0, self.saldo - self.gastado_sesion - sum(self.reservas.values()) - self.reserva)

    def autorizar(self, coste_estimado):
        coste = _numero(coste_estimado, "coste_estimado")
        if self.saldo is None:
            return False, "saldo desconocido: modo seguro"
        if self.max_por_llamada is not None and coste > self.max_por_llamada:
            return False, "coste supera maximo por llamada"
        if self.max_por_sesion is not None and self.gastado_sesion + coste > self.max_por_sesion:
            return False, "coste supera maximo de sesion"
        if self.disponible() < coste:
            return False, "saldo insuficiente tras reserva"
        return True, "autorizado"

    def reservar(self, coste_estimado):
        autorizado, motivo = self.autorizar(coste_estimado)
        if not autorizado:
            return None, motivo
        identificador = uuid.uuid4().hex
        self.reservas[identificador] = float(coste_estimado)
        self._persistir()
        return identificador, "reservado"

    def liquidar(self, identificador, coste_real=None, exito=True, modelo=None):
        if identificador not in self.reservas:
            raise ValueError("liquidacion sin reserva valida")
        estimado = self.reservas.pop(identificador)
        real = None if coste_real is None else _numero(coste_real, "coste_real")
        cargo = real if real is not None else estimado
        self.gastado_sesion += cargo
        registro = {"fecha": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "estimado": estimado, "coste_real": real,
                    "cargo_conservador": cargo, "exito": bool(exito), "modelo": modelo}
        self.llamadas.append(registro)
        self._persistir()
        return registro

    def registrar(self, coste_estimado, coste_real=None, exito=True, modelo=None):
        identificador, motivo = self.reservar(coste_estimado)
        if identificador is None:
            raise ValueError(motivo)
        return self.liquidar(identificador, coste_real, exito, modelo)

    def _persistir(self):
        if not self.ruta:
            return
        os.makedirs(os.path.dirname(self.ruta) or ".", exist_ok=True)
        with open(self.ruta + ".tmp", "w", encoding="utf-8") as fh:
            json.dump({"saldo": self.saldo, "reserva": self.reserva,
                       "gastado_sesion": self.gastado_sesion,
                       "max_por_llamada": self.max_por_llamada,
                       "max_por_sesion": self.max_por_sesion,
                       "llamadas": self.llamadas, "reservas": self.reservas}, fh, indent=2)
        os.replace(self.ruta + ".tmp", self.ruta)

    def estado(self):
        return {"saldo_confirmado": self.saldo is not None,
                "disponible": self.disponible(), "reserva": self.reserva,
                "gastado_sesion": self.gastado_sesion,
                "reservas_abiertas": len(self.reservas),
                "llamadas": len(self.llamadas)}
