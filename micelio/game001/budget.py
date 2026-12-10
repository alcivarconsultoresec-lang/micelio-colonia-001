"""Presupuesto externo opcional: cortacircuitos y modo seguro.

No contiene ni lee claves. El saldo confirmado es un dato externo; si no se
puede consultar, el presupuesto opera en MODO SEGURO y rechaza llamadas pagadas.
"""

import json
import os
import time


class Presupuesto:
    def __init__(self, saldo=None, reserva=0.0, max_por_llamada=None,
                 max_por_sesion=None, ruta=None):
        self.saldo = saldo  # None = desconocido; nunca se deduce de la clave
        self.reserva = max(0.0, float(reserva or 0.0))
        self.max_por_llamada = max_por_llamada
        self.max_por_sesion = max_por_sesion
        self.gastado_sesion = 0.0
        self.llamadas = []
        self.ruta = ruta

    def disponible(self):
        if self.saldo is None:
            return None
        return max(0.0, self.saldo - self.gastado_sesion - self.reserva)

    def autorizar(self, coste_estimado):
        """Devuelve (autorizado, motivo). Sin saldo confirmado -> no paga."""
        coste = float(coste_estimado or 0.0)
        if coste < 0:
            return False, "coste negativo"
        if self.saldo is None:
            return False, "saldo desconocido: modo seguro, no se inician llamadas pagadas"
        if self.max_por_llamada is not None and coste > self.max_por_llamada:
            return False, "coste supera el máximo por llamada"
        if self.max_por_sesion is not None and self.gastado_sesion + coste > self.max_por_sesion:
            return False, "coste supera el máximo de la sesión"
        if self.disponible() < coste:
            return False, "saldo insuficiente tras reserva"
        return True, "autorizado"

    def registrar(self, coste_estimado, coste_real=None, exito=True, modelo=None):
        real = (float(coste_real) if coste_real is not None else None)
        cargo = real if real is not None else float(coste_estimado or 0.0)
        self.gastado_sesion += cargo
        registro = {"fecha": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "coste_estimado": float(coste_estimado or 0.0),
                    "coste_real": real, "cargo_conservador": cargo,
                    "exito": bool(exito), "modelo": modelo}
        self.llamadas.append(registro)
        self._persistir()
        return registro

    def _persistir(self):
        if not self.ruta:
            return
        os.makedirs(os.path.dirname(self.ruta) or ".", exist_ok=True)
        with open(self.ruta + ".tmp", "w", encoding="utf-8") as fh:
            json.dump({"saldo": self.saldo, "reserva": self.reserva,
                       "gastado_sesion": self.gastado_sesion,
                       "max_por_llamada": self.max_por_llamada,
                       "max_por_sesion": self.max_por_sesion,
                       "llamadas": self.llamadas}, fh, indent=2)
        os.replace(self.ruta + ".tmp", self.ruta)

    def estado(self):
        return {"saldo_confirmado": self.saldo is not None,
                "disponible": self.disponible(), "reserva": self.reserva,
                "gastado_sesion": self.gastado_sesion,
                "llamadas": len(self.llamadas)}
