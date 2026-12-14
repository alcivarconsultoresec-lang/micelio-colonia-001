"""Integración del hábitat MICELIO con el entorno externo Freqtrade.

Registra las esporas de mercado dentro del núcleo persistente Habitat y delega
órdenes/recompensas en el adaptador existente. Freqtrade sigue siendo autoridad
de fills, posiciones y P&L.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from . import Habitat, Planificador, observatorio, comunicacion, chronos
from ..market.freqtrade_colonia import ColoniaFreqtrade


class HabitatFreqtrade:
    """Puente entre Habitat (identidad/memoria/eventos) y Freqtrade (mercado)."""

    DEFINICIONES = (
        ("alfa", "espora-alfa", ["mercado", "momentum", "BTC/USDT"]),
        ("beta", "espora-beta", ["mercado", "retorno", "ETH/USDT"]),
    )

    def __init__(self, raiz, client=None, stake=50.0, seed=100, state_dir=None):
        self.habitat = Habitat(raiz, "micelio-habitat-freqtrade")
        self.planificador = Planificador(self.habitat)
        self.raiz = Path(self.habitat.raiz)
        self.integracion = self.raiz / "integraciones" / "freqtrade"
        self.integracion.mkdir(parents=True, exist_ok=True)
        self.mapa_path = self.integracion / "colonias.json"
        self.mapa = self._registrar_colonias()
        # Buzones persistentes: cada colonia recibe en su propio directorio.
        self.buzones = {
            identidad: comunicacion.Buzon(
                os.path.join(self.habitat._dir_colonia(colonia_id), "buzon")
            )
            for identidad, colonia_id in self.mapa.items()
        }
        self.recursos_dir = self.raiz / "recursos_compartidos"
        self.recursos_dir.mkdir(parents=True, exist_ok=True)
        q_dir = state_dir or str(self.integracion / "q-learning")
        self.colonia = ColoniaFreqtrade(
            client=client, state_dir=q_dir, stake=stake, seed=seed
        )

    def _registrar_colonias(self):
        existentes = {c["nombre"]: c for c in self.habitat.colonias()}
        resultado = {}
        for identidad, nombre, especialidades in self.DEFINICIONES:
            colonia = existentes.get(nombre)
            if colonia is None:
                colonia = self.habitat.crear_colonia(
                    nombre, especialidades,
                    esporas=[{"id": identidad, "mision": "explorar-mercado"}],
                )
            resultado[identidad] = colonia["id"]
        temporal = self.mapa_path.with_suffix(".tmp")
        temporal.write_text(
            json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        os.replace(temporal, self.mapa_path)
        return resultado

    def _registrar_resultados(self, resultados, actualizaciones_antes):
        for resultado in resultados:
            identidad = resultado.get("espora")
            colonia_id = self.mapa.get(identidad)
            if not colonia_id:
                continue
            self.habitat.evento("freqtrade_espora", {
                "colonia": colonia_id,
                "espora": identidad,
                "plataforma": "Freqtrade",
                "par": resultado.get("pair"),
                "accion": resultado.get("action"),
                "estado": resultado.get("state"),
                "trade_id": resultado.get("trade_id"),
                "error": resultado.get("error"),
                "q_updates": resultado.get("q_updates"),
                "recompensa": resultado.get("last_reward"),
            })
            if resultado.get("error"):
                continue
            updates = int(resultado.get("q_updates") or 0)
            anterior = int(actualizaciones_antes.get(identidad, 0))
            if updates > anterior:
                recompensa = resultado.get("last_reward")
                self.habitat.aprender(
                    colonia_id,
                    f"Freqtrade: {updates - anterior} actualización(es) Q; "
                    f"recompensa realizada={recompensa}; "
                    f"par={resultado.get('pair')}; acción={resultado.get('action')}",
                )
                self.habitat.tablero.publicar("resultado_aprendizaje_mercado", {
                    "colonia": colonia_id, "espora": identidad,
                    "par": resultado.get("pair"), "q_updates": updates,
                    "recompensa": recompensa,
                })

    def ciclo(self, precios=None):
        """Avanza una ronda y la registra en Habitat.

        precios solo es una costura de prueba opcional; producción consulta el
        feed de mercado usado por el bucle Freqtrade.
        """
        antes = {s.identidad: s.updates for s in self.colonia.esporas}

        def ejecutar(_habitat):
            if precios is None:
                resultados = self.colonia.ciclo()
            else:
                resultados = []
                for espora in self.colonia.esporas:
                    bid, ask = precios[espora.symbol]
                    try:
                        resultados.append(
                            espora.step(self.colonia.client, bid, ask)
                        )
                    except Exception as exc:
                        espora.errors += 1
                        espora.save()
                        resultados.append({
                            "espora": espora.identidad, "pair": espora.pair,
                            "error": f"{type(exc).__name__}: {exc}",
                        })
            self._registrar_resultados(resultados, antes)
            self._intercambiar_lecciones()
            return resultados

        return self.habitat.ciclo(ejecutar)

    def _resolver_colonia(self, identidad_o_id):
        if identidad_o_id in self.mapa:
            return self.mapa[identidad_o_id]
        if identidad_o_id in self.mapa.values():
            return identidad_o_id
        raise ValueError("colonia o espora desconocida: %s" % identidad_o_id)

    def enviar_mensaje(self, origen, destino, asunto, cuerpo):
        """Deposita un mensaje persistente en el buzón de la colonia destino."""
        origen_id = self._resolver_colonia(origen)
        destino_id = self._resolver_colonia(destino)
        destino_key = next(k for k, v in self.mapa.items() if v == destino_id)
        ruta = self.buzones[destino_key].enviar(
            destino_id, origen_id, asunto, cuerpo
        )
        self.habitat.evento("mensaje_enviado", {
            "desde": origen_id, "hacia": destino_id, "asunto": asunto,
            "archivo": os.path.basename(ruta),
        })
        return ruta

    def recibir_mensajes(self, destino):
        """Consume mensajes persistidos y los convierte en memoria de colonia."""
        destino_id = self._resolver_colonia(destino)
        destino_key = next(k for k, v in self.mapa.items() if v == destino_id)
        mensajes = self.buzones[destino_key].recibir()
        for mensaje in mensajes:
            leccion = {
                "tipo": "mensaje_intercolonia",
                "de": mensaje.get("de"),
                "asunto": mensaje.get("asunto"),
                "cuerpo": mensaje.get("cuerpo"),
                "cuando": mensaje.get("cuando"),
            }
            self.habitat.aprender(destino_id, leccion)
            self.habitat.tablero.publicar("mensaje_recibido", {
                "colonia": destino_id, **leccion
            })
            self.habitat.evento("mensaje_recibido", {
                "colonia": destino_id, "de": mensaje.get("de"),
                "asunto": mensaje.get("asunto"),
            })
        return mensajes

    def _intercambiar_lecciones(self):
        """Consume mensajes previos y difunde lecciones nuevas en ambos sentidos."""
        # Recepción al comienzo del intercambio: los mensajes del ciclo actual
        # se consumen en el siguiente, manteniendo asincronía entre colonias.
        self.recibir_mensajes("alfa")
        self.recibir_mensajes("beta")
        for origen, destino in (("alfa", "beta"), ("beta", "alfa")):
            colonia_id = self.mapa[origen]
            memoria = self.habitat._memoria(colonia_id)
            lecciones = memoria.get("lecciones") or []
            marcador = self.integracion / ("lecciones_%s.json" % origen)
            try:
                enviados = int(marcador.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                enviados = 0
            if len(lecciones) > enviados:
                for nueva in lecciones[enviados:]:
                    leccion = nueva.get("leccion")
                    # No reenviar mensajes recibidos: evita ecos Alfa↔Beta.
                    if (isinstance(leccion, dict)
                            and leccion.get("tipo") == "mensaje_intercolonia"):
                        continue
                    self.enviar_mensaje(
                        origen, destino, "leccion_aprendida",
                        {"leccion": leccion, "fuente": "memoria_colonia"}
                    )
                temporal = marcador.with_suffix(".tmp")
                temporal.write_text(str(len(lecciones)), encoding="utf-8")
                os.replace(temporal, marcador)
        # Los mensajes se consumen en el ciclo siguiente; se conserva el buzón
        # como frontera asincrónica entre colonias.

    def adquirir_recurso(self, nombre, colonia, mision=None, ttl=30.0):
        """Adquiere un recurso compartido con lease persistente y dueño único."""
        colonia_id = self._resolver_colonia(colonia)
        recurso = chronos.Recurso(
            str(self.recursos_dir / (nombre + ".json")), nombre=nombre, ttl=ttl
        )
        obtenido = recurso.adquirir(colonia_id, mision=mision)
        self.habitat.evento("recurso_solicitado", {
            "recurso": nombre, "colonia": colonia_id, "obtenido": obtenido,
            "mision": mision,
        })
        return {"obtenido": obtenido, "estado": recurso.estado()}

    def transferir_recurso(self, nombre, destino, mision=None, ttl=30.0):
        destino_id = self._resolver_colonia(destino)
        recurso = chronos.Recurso(
            str(self.recursos_dir / (nombre + ".json")), nombre=nombre, ttl=ttl
        )
        transferido = recurso.transferir(destino_id, mision=mision)
        self.habitat.evento("recurso_transferido", {
            "recurso": nombre, "destino": destino_id, "transferido": transferido,
        })
        return {"transferido": transferido, "estado": recurso.estado()}

    def liberar_recurso(self, nombre, colonia):
        colonia_id = self._resolver_colonia(colonia)
        recurso = chronos.Recurso(
            str(self.recursos_dir / (nombre + ".json")), nombre=nombre
        )
        liberado = recurso.liberar(colonia_id)
        self.habitat.evento("recurso_liberado", {
            "recurso": nombre, "colonia": colonia_id, "liberado": liberado,
        })
        return liberado

    def transferir_capacidad(self, origen, destino, herramienta):
        origen_id = self._resolver_colonia(origen)
        destino_id = self._resolver_colonia(destino)
        resultado = self.habitat.transferir(origen_id, destino_id, herramienta)
        self.habitat.evento("capacidad_intercambiada", {
            "origen": origen_id, "destino": destino_id,
            "herramienta": herramienta, "resultado": resultado,
        })
        if resultado.get("ok"):
            self.habitat.aprender(
                destino_id, {"tipo": "capacidad_transferida",
                             "herramienta": herramienta, "desde": origen_id}
            )
            self.enviar_mensaje(
                origen_id, destino_id, "capacidad_disponible",
                {"herramienta": herramienta, "hash": resultado.get("hash")}
            )
        return resultado

    def estado(self, consultar_plataforma=True):
        estado = self.habitat.estado()
        estado["misiones"] = {
            "pendientes": len(self.planificador.pendientes()),
            "total": len(self.planificador._misiones.get("misiones", [])),
            "registros": self.planificador._misiones.get("misiones", []),
        }
        estado["capacidades"] = {
            identidad: [
                {"id": dato.get("id"), "nombre": dato.get("nombre"),
                 "tipo": dato.get("tipo"), "hash": dato.get("hash"),
                 "origen": dato.get("procedencia", {}).get("origen")}
                for dato in self.habitat.capacidades_de(self.mapa[identidad])
            ]
            for identidad in self.mapa
        }
        estado["comunicacion"] = {
            "buzones": {
                identidad: len(os.listdir(buzon.directorio))
                for identidad, buzon in self.buzones.items()
            },
            "tablero_publicaciones": len(self.habitat.tablero.todo(1000000)),
        }
        estado["mercado"] = {
            "plataforma": "Freqtrade",
            "esporas": [{
                "identidad": s.identidad,
                "colonia": self.mapa[s.identidad],
                "par": s.pair,
                "ciclos": s.cycles,
                "actualizaciones_q": s.updates,
                "estados_q": len(s.q),
                "entradas": s.entries,
                "salidas": s.exits,
                "epsilon": round(s.epsilon, 4),
                "ultima_recompensa": s.last_reward,
                "ultima_accion": s.last_action,
                "errores": s.errors,
            } for s in self.colonia.esporas],
            "conexion": (
                self.colonia.client.estado() if consultar_plataforma else None
            ),
        }
        return estado

    def encolar_mision(self, tipo, espora="alfa", parametros=None):
        """Encola una misión persistente asignada a la colonia de una espora."""
        if espora not in self.mapa:
            raise ValueError("espora desconocida: %s" % espora)
        return self.planificador.encolar(tipo, self.mapa[espora], parametros)

    def procesar_misiones(self, limite=None):
        """Procesa misiones pendientes usando el Planificador nativo de Habitat."""
        return self.planificador.procesar(limite=limite)

    def generar_observatorio(self, destino, consultar_plataforma=True):
        estado = self.estado(consultar_plataforma=consultar_plataforma)
        observatorio.generar(
            estado, destino, extra={"mercado": estado["mercado"]}
        )
        return destino
