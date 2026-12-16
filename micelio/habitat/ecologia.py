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
