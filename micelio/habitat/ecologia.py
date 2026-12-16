"""Puente persistente entre la ecología evolutiva y el hábitat cooperativo.

Las capacidades de la ecología son tareas que una espora puede ejecutar. Este
puente publica necesidades y ofertas en el tablero del hábitat, valida ofertas
con holdout y conserva memoria/eventos. No confunde una etiqueta de capacidad
ecológica con un artefacto Python ejecutable del manifiesto.
"""
import json
import os

from .nucleo import Habitat


class PuenteEcologico:
    def __init__(self, raiz, estado):
        self.habitat = Habitat(raiz, "micelio-ecologia-evolutiva")
        self.estado = estado
        self.mapa = estado.setdefault("mapa_colonias_habitat", {})
        for colonia in estado.get("colonias", []):
            self.identidad(colonia)

    def identidad(self, colonia):
        ecologica = colonia["id"]
        if ecologica not in self.mapa:
            creada = self.habitat.crear_colonia(
                "colonia-%s" % ecologica,
                sorted(set(self.estado["espacios"][colonia["habitat"]]["tareas"])))
            self.mapa[ecologica] = creada["id"]
        return self.mapa[ecologica]

    def necesidad(self, colonia, generacion, deficits):
        cid = self.identidad(colonia)
        datos = {"colonia_ecologica": colonia["id"], "colonia_habitat": cid,
                 "generacion": generacion, "habitat": colonia["habitat"],
                 "deficits": deficits, "estado": "abierta"}
        self.habitat.tablero.publicar("necesidad_ecologica", datos)
        self.habitat.evento("necesidad_ecologica_detectada", datos)
        self.habitat.aprender(cid, {"tipo": "necesidad_ecologica",
                                    "generacion": generacion, "deficits": deficits})
        return datos

    def necesidad_compatible(self, donante, receptora, capacidad):
        """Descubre en el tablero una necesidad abierta de la colonia receptora."""
        receptora_id = self.identidad(receptora)
        publicaciones = self.habitat.tablero.todo(limite=5000)
        encontrada = any(
            p.get("tipo") == "necesidad_ecologica"
            and (p.get("datos") or {}).get("colonia_habitat") == receptora_id
            and (p.get("datos") or {}).get("estado") == "abierta"
            and any((d.get("capacidad") == capacidad)
                    for d in ((p.get("datos") or {}).get("deficits") or []))
            for p in publicaciones
        )
        if encontrada:
            self.habitat.evento("necesidad_ecologica_descubierta", {
                "desde": self.identidad(donante), "hacia": receptora_id,
                "capacidad": capacidad})
        return encontrada

    def oferta(self, donante, receptora, capacidad, generacion, score_holdout):
        desde, hacia = self.identidad(donante), self.identidad(receptora)
        datos = {"desde": donante["id"], "hacia": receptora["id"],
                 "colonia_oferente": desde, "colonia_receptora": hacia,
                 "capacidad": capacidad, "generacion": generacion,
                 "score_holdout_donante": score_holdout}
        self.habitat.tablero.publicar("oferta_ecologica", datos)
        self.habitat.evento("capacidad_ecologica_ofertada", datos)
        return datos

    def aceptar(self, oferta, score_receptora_holdout, umbral):
        aceptada = float(score_receptora_holdout) >= float(umbral)
        datos = dict(oferta)
        datos.update({"aceptada": aceptada,
                      "score_holdout_receptora": float(score_receptora_holdout),
                      "umbral": float(umbral)})
        self.habitat.tablero.publicar(
            "transferencia_ecologica_aceptada" if aceptada
            else "transferencia_ecologica_rechazada", datos)
        self.habitat.evento("transferencia_ecologica_validada", datos)
        receptora = oferta["colonia_receptora"]
        self.habitat.aprender(receptora, {
            "tipo": "transferencia_ecologica", "capacidad": oferta["capacidad"],
            "aceptada": aceptada, "score_holdout": float(score_receptora_holdout)})
        return datos

    def feedback(self, colonia, capacidad, score_dev, score_holdout, generacion):
        cid = self.identidad(colonia)
        datos = {"colonia": colonia["id"], "colonia_habitat": cid,
                 "capacidad": capacidad, "score_dev": float(score_dev),
                 "score_holdout": float(score_holdout), "generacion": generacion}
        self.habitat.tablero.publicar("feedback_ecologico", datos)
        self.habitat.evento("feedback_ecologico", datos)
        self.habitat.aprender(cid, {"tipo": "feedback_ecologico", **datos})
        return datos

    def sincronizar_herramientas_ejecutables(self, rutas, colonias, generacion):
        """Introduce herramientas adquiridas en la ecología y propaga una por ciclo.

        La colonia donante se elige por compatibilidad entre etiquetas de la
        herramienta y tareas del hábitat; sin coincidencias se usa la colonia
        con mejor aptitud holdout. La receptora es la colonia más débil que aún
        no posee la herramienta. No hay parejas fijas ni se copian genomas.
        """
        from . import cooperacion
        from .manifiesto import Herramienta

        registro = self.estado.setdefault("herramientas_ejecutables", {})
        resultados = []
        for ruta in rutas or []:
            try:
                herramienta = Herramienta.cargar(ruta)
            except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as error:
                resultados.append({"ok": False, "ruta": ruta,
                                   "motivo": "manifiesto ilegible: %s" % error})
                continue
            if herramienta.id in registro:
                continue
            if herramienta.hash != herramienta._hash():
                resultados.append({"ok": False, "herramienta": herramienta.id,
                                   "motivo": "hash del manifiesto no coincide"})
                continue
            if len(herramienta.casos_holdout) < 2:
                resultados.append({"ok": False, "herramienta": herramienta.id,
                                   "motivo": "faltan dos casos holdout independientes"})
                continue
            verificacion = herramienta.verificar()
            if not verificacion.get("ok"):
                resultados.append({"ok": False, "herramienta": herramienta.id,
                                   "motivo": "fallan las pruebas internas",
                                   "verificacion": verificacion})
                continue
            if not colonias:
                continue

            etiquetas = set(str(x).lower() for x in
                            ([herramienta.tipo] + list(herramienta.etiquetas)))
            def compatibilidad(colonia):
                tareas = self.estado.get("espacios", {}).get(
                    colonia.get("habitat"), {}).get("tareas", [])
                tokens = set(str(x).lower() for x in tareas)
                return len(etiquetas & tokens)
            donante = max(colonias, key=lambda x: (
                compatibilidad(x), float(x.get("aptitud_holdout") or 0.0),
                str(x.get("id") or "")))
            donante_habitat = self.identidad(donante)
            self.habitat.registrar_herramienta(herramienta, donante_habitat)
            campeon = max(donante.get("esporas") or [{}],
                          key=lambda x: float(x.get("aptitud_holdout") or 0.0))
            campeon["herramientas"] = sorted(
                set(campeon.get("herramientas") or []) | {herramienta.id})
            registro[herramienta.id] = {
                "id": herramienta.id, "hash": herramienta.hash,
                "tipo": herramienta.tipo, "etiquetas": list(herramienta.etiquetas),
                "colonia_oferente": donante["id"], "receptores": [],
                "generacion_adquirida": generacion,
                "procedencia": herramienta.procedencia,
            }
            publicacion = {
                "herramienta": herramienta.id, "hash": herramienta.hash,
                "tipo": herramienta.tipo, "etiquetas": list(herramienta.etiquetas),
                "colonia_ecologica": donante["id"],
                "colonia_habitat": donante_habitat,
                "generacion": generacion,
            }
            self.habitat.tablero.publicar("herramienta_ejecutable_disponible", publicacion)
            self.habitat.evento("herramienta_ejecutable_adquirida_por_ecologia", publicacion)
            resultados.append({"ok": True, "evento": "adquirida",
                               "herramienta": herramienta.id,
                               "donante": donante["id"]})

        # Cada herramienta busca una sola receptora nueva por generación. La
        # demanda surge de la ausencia real del artefacto; se prioriza la colonia
        # con menor aptitud holdout para favorecer la especialización cooperativa.
        for herramienta_id, ficha in sorted(registro.items()):
            herramienta = self.habitat.herramienta(herramienta_id)
            if herramienta is None or herramienta.hash != ficha.get("hash"):
                continue
            donante = next((x for x in colonias
                            if x.get("id") == ficha.get("colonia_oferente")), None)
            if donante is None:
                continue
            receptores_previos = set(ficha.get("receptores") or [])
            candidatos = []
            for colonia in colonias:
                if colonia.get("id") == donante.get("id"):
                    continue
                if colonia.get("id") in receptores_previos:
                    continue
                if any(herramienta_id in (e.get("herramientas") or [])
                       for e in (colonia.get("esporas") or [])):
                    continue
                candidatos.append(colonia)
            if not candidatos:
                continue
            receptora = min(candidatos, key=lambda x: (
                float(x.get("aptitud_holdout") or 0.0), str(x.get("id") or "")))
            origen_id, destino_id = self.identidad(donante), self.identidad(receptora)
            necesidad = cooperacion.detectar_necesidad(
                self.habitat, destino_id, capacidad=herramienta.tipo,
                especialidades=sorted(set([herramienta.tipo] + herramienta.etiquetas)),
                evidencia={"tipo": "herramienta_ejecutable_ausente",
                           "herramienta": herramienta_id,
                           "hash_esperado": herramienta.hash,
                           "aptitud_holdout_receptora": receptora.get("aptitud_holdout"),
                           "generacion": generacion})
            descubiertas = cooperacion.descubrir_necesidades(
                self.habitat, origen_id,
                especialidades=sorted(set([herramienta.tipo] + herramienta.etiquetas)))
            solicitud_id = necesidad["solicitud_id"]
            if not any(x.get("solicitud_id") == solicitud_id for x in descubiertas):
                resultados.append({"ok": False, "evento": "no_descubierta",
                                   "herramienta": herramienta_id,
                                   "receptora": receptora["id"]})
                continue
            oferta = cooperacion.ofrecer_capacidad(
                self.habitat, origen_id, solicitud_id, herramienta_id)
            if not oferta.get("ok"):
                resultados.append({"ok": False, "evento": "oferta_rechazada",
                                   "herramienta": herramienta_id,
                                   "motivo": oferta.get("motivo")})
                continue
            transferencia = cooperacion.evaluar_y_transferir(
                self.habitat, destino_id, solicitud_id, oferta["oferta_id"],
                herramienta.casos_holdout)
            if not transferencia.get("ok"):
                resultados.append({"ok": False, "evento": "transferencia_rechazada",
                                   "herramienta": herramienta_id,
                                   "receptora": receptora["id"],
                                   "motivo": transferencia.get("motivo"),
                                   "pruebas": transferencia.get("pruebas")})
                continue

            campeon_receptor = max(
                receptora.get("esporas") or [{}],
                key=lambda x: float(x.get("aptitud_holdout") or 0.0))
            campeon_receptor["herramientas"] = sorted(
                set(campeon_receptor.get("herramientas") or []) | {herramienta_id})
            ficha.setdefault("receptores", []).append(receptora["id"])
            caso = herramienta.casos_holdout[0]
            feedback = cooperacion.ejecutar_y_devolver_feedback(
                self.habitat, destino_id, herramienta_id,
                caso.get("entrada") or {}, caso.get("salida"))
            evento = {
                "herramienta": herramienta_id, "hash": herramienta.hash,
                "desde": donante["id"], "hacia": receptora["id"],
                "generacion": generacion,
                "holdout": transferencia["pruebas"],
                "ejecutada_en_destino": bool(feedback.get("ok")),
                "feedback": feedback,
            }
            self.habitat.tablero.publicar("herramienta_ejecutable_transferida", evento)
            self.habitat.evento("herramienta_ejecutable_heredada", evento)
            self.habitat.aprender(destino_id, {
                "tipo": "herramienta_ejecutable_heredada",
                "herramienta": herramienta_id, "desde": donante["id"],
                "hash": herramienta.hash, "generacion": generacion})
            resultados.append({"ok": True, "evento": "transferida",
                               "herramienta": herramienta_id,
                               "desde": donante["id"], "hacia": receptora["id"],
                               "ejecutada_en_destino": bool(feedback.get("ok")),
                               "holdout": transferencia["pruebas"]})
        return resultados

