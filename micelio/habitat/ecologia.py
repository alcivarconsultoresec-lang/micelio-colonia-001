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

    @staticmethod
    def _salida_coincide(salida, esperado):
        if not isinstance(esperado, dict):
            return salida == esperado
        if not isinstance(salida, dict):
            return False
        for clave, valor in esperado.items():
            obtenido = salida.get(clave)
            if isinstance(valor, (int, float)) and not isinstance(valor, bool):
                try:
                    if abs(float(obtenido) - float(valor)) > 1e-6:
                        return False
                except (TypeError, ValueError):
                    return False
            elif obtenido != valor:
                return False
        return True

    def _ejecutar_misiones_herramienta(self, herramienta, colonia, generacion):
        """Deja que una colonia use herramientas instaladas en misiones nuevas.

        Las misiones de uso son distintas de desarrollo y holdout. Si hay varias
        herramientas locales compatibles con la misma misión, se elige la de
        mayor utilidad histórica medida; los empates se resuelven por ID.
        """
        if herramienta is None or not herramienta.casos_uso:
            return []
        colonia_habitat = self.identidad(colonia)
        instaladas = {item.get("id") for item in
                      self.habitat.capacidades_de(colonia_habitat)}
        registro = self.estado.setdefault("herramientas_ejecutables", {})
        resultados = []
        for caso in herramienta.casos_uso:
            mision = str(caso.get("mision") or caso.get("nombre") or herramienta.id)
            etiquetas_requeridas = set(str(x).lower() for x in
                                       (caso.get("etiquetas") or []))
            candidatas = []
            for herramienta_id in sorted(instaladas):
                disponible = self.habitat.herramienta(herramienta_id)
                if disponible is None:
                    continue
                if not any(str(x.get("mision") or x.get("nombre") or disponible.id) == mision
                           for x in disponible.casos_uso):
                    continue
                etiquetas = set(str(x).lower() for x in
                                ([disponible.tipo] + list(disponible.etiquetas)))
                if etiquetas_requeridas and not (etiquetas_requeridas & etiquetas):
                    continue
                candidatas.append(disponible)
            if not candidatas:
                resultados.append({"ok": False, "mision": mision,
                                   "motivo": "ninguna herramienta local compatible"})
                continue

            def utilidad_previa(candidata):
                datos = (registro.get(candidata.id) or {}).get("utilidad", {}).get(mision, {})
                return float(datos.get("score", -1.0)), candidata.id

            elegida = max(candidatas, key=utilidad_previa)
            ejecucion = elegida.ejecutar(caso.get("entrada") or {})
            esperado = caso.get("salida")
            ok = bool(ejecucion.ok and self._salida_coincide(ejecucion.salida, esperado))
            ficha = registro.setdefault(elegida.id, {})
            por_mision = ficha.setdefault("utilidad", {}).setdefault(
                mision, {"ejecuciones": 0, "aciertos": 0, "score": 0.0})
            por_mision["ejecuciones"] += 1
            por_mision["aciertos"] += int(ok)
            por_mision["score"] = round(
                por_mision["aciertos"] / por_mision["ejecuciones"], 6)
            evento = {
                "mision": mision, "herramienta": elegida.id,
                "hash": elegida.hash, "colonia": colonia["id"],
                "colonia_habitat": colonia_habitat,
                "generacion": generacion, "ok": ok,
                "salida": ejecucion.salida, "esperado": esperado,
                "score_utilidad": por_mision["score"],
                "duracion_ms": ejecucion.duracion_ms,
                "error": ejecucion.error,
            }
            self.habitat.tablero.publicar("mision_herramienta_ejecutada", evento)
            self.habitat.evento("mision_herramienta_ejecutada", evento)
            self.habitat.aprender(colonia_habitat, {
                "tipo": "mision_herramienta", "mision": mision,
                "herramienta": elegida.id, "ok": ok,
                "score_utilidad": por_mision["score"]})
            resultados.append(evento)
        return resultados

    def _componer_herramientas_adquiridas(self, herramientas, colonias, generacion):
        """Compone dos artefactos compatibles que una misma colonia ya posee.

        La composición se deriva de contratos, pero no se acepta por compatibilidad
        solamente: se construyen salidas esperadas ejecutando cada dependencia por
        separado, se prueba el pipeline completo y se reservan casos independientes
        para transferencia y misiones posteriores.
        """
        from . import programador

        if len(herramientas or []) < 2:
            return [{"ok": False, "evento": "composicion_sin_suficientes_herramientas",
                     "cantidad": len(herramientas or [])}]
        registro = self.estado.setdefault("herramientas_ejecutables", {})
        resultados = []
        caminos = programador.descubrir_caminos(herramientas, max_pasos=2)
        if not caminos:
            return [{"ok": False, "evento": "sin_pares_compatibles",
                     "herramientas": [h.id for h in herramientas],
                     "contratos": [h.contrato for h in herramientas]}]
        for camino in caminos:
            if len(camino) != 2:
                continue
            primera, segunda = camino
            if len(primera.casos_holdout) < 2 or not primera.casos_uso:
                resultados.append({"ok": False, "evento": "composicion_sin_casos",
                                   "dependencias": [primera.id, segunda.id],
                                   "holdout": len(primera.casos_holdout),
                                   "casos_uso": len(primera.casos_uso)})
                continue
            dependencias = [primera.id, segunda.id]
            if any(set(ficha.get("dependencias") or []) == set(dependencias)
                   for ficha in registro.values()):
                continue

            comunes = []
            for colonia in colonias:
                local = {item.get("id") for item in
                         self.habitat.capacidades_de(self.identidad(colonia))}
                if set(dependencias).issubset(local):
                    comunes.append(colonia)
            if not comunes:
                resultados.append({"ok": False, "evento": "dependencias_no_co_localizadas",
                                   "dependencias": dependencias,
                                   "colonias": [x.get("id") for x in colonias],
                                   "capacidades": {
                                       x.get("id"): [v.get("id") for v in
                                                     self.habitat.capacidades_de(self.identidad(x))]
                                       for x in colonias}})
                continue
            donante = max(comunes, key=lambda x: (
                float(x.get("aptitud_holdout") or 0.0), str(x.get("id") or "")))
            donante_habitat = self.identidad(donante)
            try:
                compuesta = programador.sintetizar_cadena(donante_habitat, camino)
            except (TypeError, ValueError, KeyError) as error:
                resultados.append({"ok": False, "evento": "composicion_rechazada",
                                   "dependencias": dependencias, "motivo": str(error)})
                continue

            def preparar_caso(caso, nombre, mision=None):
                entrada = dict(caso.get("entrada") or {})
                salida_a = primera.ejecutar(entrada)
                if (not salida_a.ok or
                        (caso.get("salida") is not None and salida_a.salida != caso.get("salida"))):
                    return None
                contrato_b = segunda.contrato.get("entrada") or {}
                entrada_b = {}
                for campo in contrato_b.get("campos") or []:
                    if campo in (salida_a.salida or {}):
                        entrada_b[campo] = salida_a.salida[campo]
                    elif campo == "texto":
                        entrada_b[campo] = entrada.get("texto")
                    else:
                        return None
                for campo in contrato_b.get("opcionales") or []:
                    if campo in (salida_a.salida or {}):
                        entrada_b[campo] = salida_a.salida[campo]
                salida_b = segunda.ejecutar(entrada_b)
                if not salida_b.ok:
                    return None
                esperado = {"paso0": salida_a.salida, "paso1": salida_b.salida}
                ejecucion = compuesta.ejecutar(entrada)
                if not ejecucion.ok or ejecucion.salida != esperado:
                    return None
                ficha = {"nombre": nombre, "entrada": entrada, "salida": esperado}
                if mision:
                    ficha["mision"] = mision
                    ficha["etiquetas"] = sorted(set(
                        [primera.tipo, segunda.tipo] +
                        list(primera.etiquetas) + list(segunda.etiquetas)))
                return ficha

            holdout = []
            for indice, caso in enumerate(primera.casos_holdout):
                ficha = preparar_caso(caso, "composicion-holdout-%d" % indice)
                if ficha:
                    holdout.append(ficha)
            usos = []
            sufijo = str(segunda.tipo or "herramienta").lower()
            for indice, caso in enumerate(primera.casos_uso):
                mision_base = str(caso.get("mision") or caso.get("nombre") or primera.id)
                mision = "%s_compuesta_%s" % (mision_base, sufijo)
                ficha = preparar_caso(
                    caso, "composicion-uso-%d" % indice, mision=mision)
                if ficha:
                    usos.append(ficha)
            if len(holdout) < 2 or not usos:
                resultados.append({"ok": False, "evento": "composicion_rechazada",
                                   "dependencias": dependencias,
                                   "motivo": "no se pudieron generar dos holdouts y una misión"})
                continue

            compuesta.casos_holdout = holdout
            compuesta.casos_uso = usos
            compuesta.etiquetas = sorted(set(
                ["composicion"] + [primera.tipo, segunda.tipo] +
                list(primera.etiquetas) + list(segunda.etiquetas)))
            compuesta.pruebas = [
                {"nombre": caso["nombre"], "entrada": caso["entrada"],
                 "salida": caso["salida"]} for caso in holdout
            ]
            compuesta.hash = compuesta._hash()
            verificacion = compuesta.verificar()
            if not verificacion.get("ok"):
                resultados.append({"ok": False, "evento": "composicion_rechazada",
                                   "dependencias": dependencias,
                                   "motivo": "falló la verificación del artefacto compuesto",
                                   "verificacion": verificacion})
                continue

            self.habitat.registrar_herramienta(compuesta, donante_habitat)
            registro[compuesta.id] = {
                "id": compuesta.id, "hash": compuesta.hash,
                "tipo": compuesta.tipo, "etiquetas": list(compuesta.etiquetas),
                "colonia_oferente": donante["id"], "receptores": [],
                "generacion_adquirida": generacion,
                "procedencia": compuesta.procedencia, "utilidad": {},
                "dependencias": dependencias, "misiones": [],
            }
            evento = {
                "herramienta": compuesta.id, "hash": compuesta.hash,
                "dependencias": dependencias, "colonia": donante["id"],
                "colonia_habitat": donante_habitat, "generacion": generacion,
                "holdout": len(holdout), "misiones": len(usos),
                "sintesis": "contratos_y_ejecucion_independiente",
            }
            self.habitat.tablero.publicar("herramienta_compuesta_disponible", evento)
            self.habitat.evento("herramienta_compuesta_por_colonia", evento)
            resultados.append({"ok": True, "evento": "compuesta",
                               "herramienta": compuesta.id,
                               "dependencias": dependencias,
                               "colonia": donante["id"]})
        return resultados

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
        herramientas_nuevas = []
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
                "procedencia": herramienta.procedencia, "utilidad": {},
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
            herramientas_nuevas.append(herramienta)
            resultados.append({"ok": True, "evento": "adquirida",
                               "herramienta": herramienta.id,
                               "donante": donante["id"]})

        # La colonia que posee dos artefactos compatibles puede crear un tercero.
        # El nuevo artefacto entra en el mismo circuito de necesidades y transferencia.
        if herramientas_nuevas:
            resultados.extend(self._componer_herramientas_adquiridas(
                herramientas_nuevas, colonias, generacion))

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
            misiones = self._ejecutar_misiones_herramienta(
                self.habitat.herramienta(herramienta_id), receptora, generacion
            ) if feedback.get("ok") else []
            ficha.setdefault("misiones", []).extend(misiones)
            evento = {
                "herramienta": herramienta_id, "hash": herramienta.hash,
                "desde": donante["id"], "hacia": receptora["id"],
                "generacion": generacion,
                "holdout": transferencia["pruebas"],
                "ejecutada_en_destino": bool(feedback.get("ok")),
                "feedback": feedback, "misiones": misiones,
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
                               "holdout": transferencia["pruebas"],
                               "misiones": misiones})
        return resultados

