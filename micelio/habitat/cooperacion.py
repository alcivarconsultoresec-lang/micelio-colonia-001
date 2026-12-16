"""Cooperación autónoma entre colonias a partir de contratos verificables.

El coordinador no conoce nombres de colonias ni tipos de herramienta: descubre
manifiestos instalados, forma pares compatibles, registra la decisión, compone,
transfiere y prueba la capacidad en la colonia solicitante.
"""
from __future__ import annotations

import json
import os
import time

from . import programador


def _ahora():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _campos(contrato, lado):
    return set(((contrato or {}).get(lado) or {}).get("campos") or [])


class CoordinadorCooperacion:
    VERSION = 1

    def __init__(self, habitat):
        self.habitat = habitat
        self.directorio = os.path.join(habitat.raiz, "cooperacion")
        os.makedirs(self.directorio, exist_ok=True)
        self.ruta = os.path.join(self.directorio, "solicitudes.jsonl")

    def _registrar(self, evento, datos):
        registro = {"version": self.VERSION, "cuando": _ahora(),
                    "evento": evento, "datos": datos}
        with open(self.ruta, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(registro, ensure_ascii=False, sort_keys=True) + "\n")
        self.habitat.evento("cooperacion_" + evento, datos)
        self.habitat.tablero.publicar("cooperacion_" + evento, datos)
        return registro

    def historial(self):
        salida = []
        try:
            with open(self.ruta, encoding="utf-8") as handle:
                for linea in handle:
                    if linea.strip():
                        salida.append(json.loads(linea))
        except FileNotFoundError:
            pass
        return salida

    def descubrir(self):
        """Devuelve ofertas reales, verificadas y con procedencia."""
        propietarios = {}
        ofertas = []
        for colonia in self.habitat.colonias():
            colonia_id = colonia["id"]
            for dato in self.habitat.capacidades_de(colonia_id):
                herramienta = self.habitat.herramienta(dato.get("id"))
                if herramienta is None:
                    continue
                verificacion = herramienta.verificar()
                oferta = {
                    "colonia": colonia_id,
                    "nombre_colonia": colonia.get("nombre"),
                    "herramienta": herramienta.id,
                    "tipo": herramienta.tipo,
                    "entrada": herramienta.contrato.get("entrada") or {},
                    "salida": herramienta.contrato.get("salida") or {},
                    "hash": herramienta.hash,
                    "procedencia": herramienta.procedencia,
                    "coste_estimado": float(getattr(herramienta, "coste_estimado", 0.0)),
                    "verificada": bool(verificacion.get("ok")),
                    "evidencia": verificacion,
                }
                if oferta["verificada"]:
                    ofertas.append(oferta)
                    propietarios[herramienta.id] = colonia_id
        return ofertas

    def solicitar(self, solicitante, contrato, solicitud_id=None):
        """Persiste una necesidad sin indicar quién debe resolverla."""
        ids = {c["id"] for c in self.habitat.colonias()}
        if solicitante not in ids:
            raise ValueError("colonia solicitante desconocida")
        entrada = contrato.get("entrada") or {}
        salida = contrato.get("salida") or {}
        if not entrada.get("campos") or not salida.get("campos"):
            raise ValueError("el contrato necesita campos de entrada y salida")
        if solicitud_id is None:
            solicitud_id = "coop-%04d" % (len(self.historial()) + 1)
        if any(r.get("datos", {}).get("solicitud") == solicitud_id
               for r in self.historial()):
            raise ValueError("solicitud duplicada: %s" % solicitud_id)
        solicitud = {
            "solicitud": solicitud_id, "solicitante": solicitante,
            "contrato": contrato, "estado": "pendiente", "creada": _ahora(),
        }
        self._registrar("solicitud", solicitud)
        return solicitud

    def candidatos(self, solicitud):
        """Busca pipelines compatibles sin fijar identidad ni tipo de colonia."""
        ofertas = self.descubrir()
        por_id = {o["herramienta"]: o for o in ofertas}
        herramientas = []
        for oferta in ofertas:
            herramienta = self.habitat.herramienta(oferta["herramienta"])
            if herramienta is not None:
                herramientas.append(herramienta)
        pares = programador.descubrir_pares(herramientas)
        solicitante = solicitud["solicitante"]
        contrato = solicitud["contrato"]
        requeridos_entrada = _campos(contrato, "entrada")
        requeridos_salida = _campos(contrato, "salida")
        candidatos = []
        for par in pares:
            a, b = por_id.get(par["a"]), por_id.get(par["b"])
            if not a or not b or a["colonia"] == b["colonia"]:
                continue
            if solicitante in (a["colonia"], b["colonia"]):
                continue
            # La necesidad debe aceptar la entrada de A y el resultado de B.
            if not requeridos_entrada.issubset(_campos({"entrada": a["entrada"]}, "entrada")):
                continue
            # La síntesis de pipeline declara una salida estable, independiente
            # de los tipos concretos de sus dos componentes.
            salida_pipeline = {"paso_a", "paso_b", "comunes"}
            if not requeridos_salida.issubset(salida_pipeline):
                continue
            candidatos.append({
                "a": par["a"], "b": par["b"],
                "proveedor_a": a["colonia"], "proveedor_b": b["colonia"],
                "campos_compartidos": par["campos_compartidos"],
                "puntuacion": len(par["campos_compartidos"]),
                "coste_estimado": a["coste_estimado"] + b["coste_estimado"],
            })
        return sorted(candidatos,
                      key=lambda x: (-x["puntuacion"], x["coste_estimado"],
                                     x["a"], x["b"]))

    def cooperar(self, solicitud):
        """Selecciona, sintetiza, verifica, transfiere y ejecuta una capacidad."""
        candidatos = self.candidatos(solicitud)
        if not candidatos:
            resultado = {"ok": False, "solicitud": solicitud["solicitud"],
                         "motivo": "sin_combinaciones_compatibles",
                         "candidatos": 0}
            self._registrar("rechazo", resultado)
            return resultado
        elegido = candidatos[0]
        a = self.habitat.herramienta(elegido["a"])
        b = self.habitat.herramienta(elegido["b"])
        propietario = elegido["proveedor_a"]
        solicitante = solicitud["solicitante"]
        compuesto = programador.sintetizar_pipeline(propietario, a, b)
        verificacion = programador.verificar_pipeline(compuesto, a, b)
        decision = {
            "solicitud": solicitud["solicitud"], "seleccionado": elegido,
            "candidatos_evaluados": len(candidatos),
            "criterio": "campos_compartidos_desc,coste_estimado_asc,ids_asc",
            "verificacion": verificacion,
        }
        self._registrar("seleccion", decision)
        if not verificacion.get("ok"):
            resultado = {"ok": False, "motivo": "pipeline_no_verificado",
                         "verificacion": verificacion, "seleccion": decision}
            self._registrar("rechazo", resultado)
            return resultado
        self.habitat.registrar_herramienta(compuesto, propietario)
        transferencia = self.habitat.transferir(propietario, solicitante, compuesto.id)
        if not transferencia.get("ok") or not transferencia.get("verificada"):
            resultado = {"ok": False, "motivo": "transferencia_no_verificada",
                         "transferencia": transferencia, "seleccion": decision}
            self._registrar("rechazo", resultado)
            return resultado
        caso = (a.pruebas or [{}])[0].get("entrada") or {}
        ejecucion = compuesto.ejecutar(caso)
        if not ejecucion.ok:
            resultado = {"ok": False, "motivo": "ejecucion_receptora_fallida",
                         "error": ejecucion.error, "seleccion": decision}
            self._registrar("rechazo", resultado)
            return resultado
        leccion = {
            "tipo": "capacidad_cooperativa_recibida",
            "herramienta": compuesto.id, "hash": compuesto.hash,
            "proveedores": [elegido["proveedor_a"], elegido["proveedor_b"]],
            "salida_validada": ejecucion.salida,
            "reutilizable": True,
        }
        self.habitat.aprender(solicitante, leccion)
        resultado = {
            "ok": True, "solicitud": solicitud["solicitud"],
            "solicitante": solicitante, "herramienta": compuesto.id,
            "proveedores": [elegido["proveedor_a"], elegido["proveedor_b"]],
            "seleccion": decision, "transferencia": transferencia,
            "ejecucion": ejecucion.salida, "hash": compuesto.hash,
        }
        self._registrar("completada", resultado)
        return resultado

    def reutilizar(self, colonia_id, herramienta_id, entrada):
        """Carga desde el inventario persistente de la colonia y vuelve a ejecutar."""
        inventario = {x.get("id") for x in self.habitat.capacidades_de(colonia_id)}
        if herramienta_id not in inventario:
            return {"ok": False, "error": "capacidad_no_instalada"}
        herramienta = self.habitat.herramienta(herramienta_id)
        if herramienta is None:
            return {"ok": False, "error": "artefacto_no_persistido"}
        resultado = herramienta.ejecutar(entrada)
        if not resultado.ok:
            return {"ok": False, "error": resultado.error}
        self.habitat.aprender(colonia_id, {
            "tipo": "capacidad_cooperativa_reutilizada",
            "herramienta": herramienta_id, "hash": herramienta.hash,
            "salida": resultado.salida,
        })
        self._registrar("reutilizacion", {
            "colonia": colonia_id, "herramienta": herramienta_id,
            "hash": herramienta.hash, "salida": resultado.salida,
        })
        return {"ok": True, "salida": resultado.salida}
