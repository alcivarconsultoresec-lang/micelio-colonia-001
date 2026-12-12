"""Integración del hábitat MICELIO con el entorno externo Freqtrade.

Registra las esporas de mercado dentro del núcleo persistente Habitat y delega
órdenes/recompensas en el adaptador existente. Freqtrade sigue siendo autoridad
de fills, posiciones y P&L.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from . import Habitat, Planificador, observatorio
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
            return resultados

        return self.habitat.ciclo(ejecutar)

    def estado(self, consultar_plataforma=True):
        estado = self.habitat.estado()
        estado["misiones"] = {
            "pendientes": len(self.planificador.pendientes()),
            "total": len(self.planificador._misiones.get("misiones", [])),
            "registros": self.planificador._misiones.get("misiones", []),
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
