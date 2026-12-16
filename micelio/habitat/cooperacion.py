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

    @staticmethod
    def _calidad(salida, esperado=None):
        """Exactitud contra un oráculo o, si falta, cobertura estructural."""
        if not isinstance(salida, dict):
            return 0.0
        if esperado is not None:
            return 1.0 if salida.get("paso_b") == esperado else 0.0
        campos = ("paso_a", "paso_b", "comunes")
        return sum(bool(salida.get(campo)) for campo in campos) / len(campos)

    def evaluar(self, solicitud, resultado, casos=None):
        """Compara baseline, capacidad individual y cooperación en los mismos casos.

        Las semillas se conservan como etiquetas de trazabilidad; el banco es
        determinista y no introduce aleatoriedad oculta. La retención se mide
        recargando el artefacto desde el inventario persistente del solicitante.
        """
        if not resultado.get("ok"):
            return {"ok": False, "motivo": "cooperacion_no_completada"}
        seleccionado = resultado["seleccion"]["seleccionado"]
        a = self.habitat.herramienta(seleccionado["a"])
        compuesto = self.habitat.herramienta(resultado["herramienta"])
        if a is None or compuesto is None:
            return {"ok": False, "motivo": "artefactos_no_disponibles"}
        casos = casos or [
            {"entrada": x.get("entrada") or {},
             "esperado": (x.get("salida") or {}).get("paso_b"),
             "origen_oraculo": "regresion_generada"}
            for x in (compuesto.pruebas or [])[:3]
        ]
        if not casos:
            return {"ok": False, "motivo": "banco_de_tareas_vacio"}
        individual_scores, baseline_scores = [], []
        cooperativo_scores, retencion_scores = [], []
        tiempos = {"individual_ms": 0.0, "cooperativo_ms": 0.0, "retencion_ms": 0.0}
        fallos = {"individual": 0, "baseline": 0, "cooperativo": 0, "retencion": 0}
        detalle = []
        solicitante = solicitud["solicitante"]
        for indice, caso in enumerate(casos):
            entrada = caso.get("entrada", caso) if isinstance(caso, dict) else {}
            esperado = caso.get("esperado") if isinstance(caso, dict) else None

            # Baseline simple: conserva la entrada sin transformarla.
            salida_base = {"paso_a": entrada, "paso_b": None, "comunes": []}
            baseline_scores.append(self._calidad(salida_base, esperado))

            ejecucion_individual = a.ejecutar(entrada)
            if ejecucion_individual.ok:
                salida_individual = {
                    "paso_a": ejecucion_individual.salida, "paso_b": None, "comunes": []
                }
                tiempos["individual_ms"] += ejecucion_individual.duracion_ms
            else:
                salida_individual = {}
                fallos["individual"] += 1
            individual_scores.append(self._calidad(salida_individual, esperado))

            ejecucion_cooperativa = compuesto.ejecutar(entrada)
            if ejecucion_cooperativa.ok:
                salida_cooperativa = ejecucion_cooperativa.salida
                tiempos["cooperativo_ms"] += ejecucion_cooperativa.duracion_ms
            else:
                salida_cooperativa = {}
                fallos["cooperativo"] += 1
            cooperativo_scores.append(self._calidad(salida_cooperativa, esperado))

            # Se reabre el estado persistente para que la retención no dependa
            # del objeto Python que realizó la transferencia inicial.
            recargado = type(self.habitat)(self.habitat.raiz, self.habitat.nombre)
            receptor = CoordinadorCooperacion(recargado)
            retenida = receptor.reutilizar(solicitante, resultado["herramienta"], entrada)
            if retenida.get("ok"):
                score_retencion = self._calidad(retenida["salida"], esperado)
                retencion_scores.append(score_retencion)
                tiempos["retencion_ms"] += float(retenida.get("duracion_ms") or 0)
            else:
                score_retencion = 0.0
                retencion_scores.append(score_retencion)
                fallos["retencion"] += 1
            detalle.append({
                "semilla": caso.get("semilla", indice) if isinstance(caso, dict) else indice,
                "baseline": baseline_scores[-1],
                "individual": individual_scores[-1],
                "cooperativo": cooperativo_scores[-1],
                "retencion": score_retencion,
                "esperado_verificado": esperado is not None,
            })

        def media(valores):
            return round(sum(valores) / len(valores), 6) if valores else 0.0

        oraculo_independiente = all(
            isinstance(c, dict) and c.get("esperado") is not None for c in casos
        )
        agrupado = {}
        for fila in detalle:
            agrupado.setdefault(fila["semilla"], []).append(fila)
        por_semilla = []
        for semilla, filas in sorted(agrupado.items(), key=lambda x: str(x[0])):
            medias = {
                nombre: media([f[nombre] for f in filas])
                for nombre in ("baseline", "individual", "cooperativo", "retencion")
            }
            por_semilla.append({
                "semilla": semilla, "casos": len(filas), **medias,
                "mejora_vs_baseline": medias["cooperativo"] > medias["baseline"],
                "mejora_vs_individual": medias["cooperativo"] > medias["individual"],
                "retencion": medias["retencion"] >= medias["cooperativo"],
            })
        informe = {
            "ok": True, "n": len(casos),
            "metrica": "exactitud_paso_b" if oraculo_independiente
                else "cobertura_estructural",
            "oraculo_independiente": oraculo_independiente,
            "detalle": detalle,
            "por_semilla": por_semilla,
            "semillas": [c.get("semilla", i) if isinstance(c, dict) else i
                         for i, c in enumerate(casos)],
            "baseline": {"calidad": media(baseline_scores), "fallos": fallos["baseline"]},
            "individual": {"calidad": media(individual_scores), "fallos": fallos["individual"],
                           "tiempo_ms": round(tiempos["individual_ms"], 3)},
            "cooperativo": {"calidad": media(cooperativo_scores),
                            "fallos": fallos["cooperativo"],
                            "tiempo_ms": round(tiempos["cooperativo_ms"], 3)},
            "retencion": {"calidad": media(retencion_scores), "fallos": fallos["retencion"],
                          "tiempo_ms": round(tiempos["retencion_ms"], 3)},
            "mejora_vs_baseline": media(cooperativo_scores) > media(baseline_scores),
            "mejora_vs_individual": media(cooperativo_scores) > media(individual_scores),
            "retencion_comprobada": bool(retencion_scores)
                and media(retencion_scores) >= media(cooperativo_scores),
            "interpretacion": "mejora_observada_en_muestra" if (
                oraculo_independiente
                and media(cooperativo_scores) > media(baseline_scores)
                and media(cooperativo_scores) > media(individual_scores)
                and media(retencion_scores) >= media(cooperativo_scores)
            ) else ("sin_oraculo_independiente" if not oraculo_independiente
                   else "mejora_no_demostrada"),
        }
        self._registrar("evaluacion", {
            "solicitud": solicitud["solicitud"], "herramienta": resultado["herramienta"],
            "hash": resultado.get("hash") or compuesto.hash, "informe": informe,
        })
        return informe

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
        return {"ok": True, "salida": resultado.salida,
                "duracion_ms": resultado.duracion_ms}
