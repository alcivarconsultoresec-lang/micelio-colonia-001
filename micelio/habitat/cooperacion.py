"""Cooperación emergente entre colonias mediante necesidades y ofertas.

Ciclo en cinco pasos:
1. una colonia detecta y publica una necesidad concreta;
2. otras colonias descubren solicitudes compatibles en el tablero;
3. una colonia ofrece una herramienta que ya posee;
4. la receptora valida hash, pruebas propias y holdout independiente antes de instalar;
5. la receptora ejecuta la capacidad y publica el resultado para actualizar memoria.

No hay parejas preasignadas ni rutas emisora/receptora codificadas.
"""
import hashlib
import json
import re
import uuid


def _tokens(*valores):
    texto = " ".join(str(v or "") for v in valores).lower()
    return set(re.findall(r"[a-z0-9áéíóúñ_-]+", texto))


def _publicaciones(habitat, tipo, limite=1000):
    return [p for p in habitat.tablero.todo(limite=limite)
            if p.get("tipo") == tipo]


def _resuelta(habitat, solicitud_id):
    return any((p.get("datos") or {}).get("solicitud_id") == solicitud_id
               for p in _publicaciones(habitat, "necesidad_resuelta"))

def _hash_valido(herramienta):
    """Comprueba el contenido actual, no solo el hash almacenado en el JSON."""
    try:
        return herramienta.hash == herramienta._hash()
    except Exception:  # noqa: BLE001 - un artefacto ilegible no es confiable
        return False


def detectar_necesidad(habitat, colonia_id, capacidad=None, evidencia=None,
                       especialidades=None, umbral=0.8):
    """Infiere la capacidad ausente desde resultados y publica evidencia.

    Si no se proporciona el nombre de la capacidad, selecciona la evaluación
    con mayor déficit respecto a su objetivo y usa su tarea/capacidad como
    necesidad. El nombre explícito queda disponible para diagnósticos externos.
    """
    if not isinstance(evidencia, dict) or not evidencia:
        raise ValueError("la necesidad requiere evidencia")
    if not capacidad:
        evaluaciones = evidencia.get("evaluaciones") or []
        deficientes = []
        for item in evaluaciones:
            try:
                score = float(item.get("score"))
                objetivo = float(item.get("objetivo", umbral))
            except (TypeError, ValueError, AttributeError):
                continue
            if score < objetivo and (item.get("capacidad") or item.get("tarea")):
                deficientes.append((score - objetivo, item))
        if deficientes:
            capacidad = min(deficientes, key=lambda par: par[0])[1].get(
                "capacidad") or min(deficientes, key=lambda par: par[0])[1].get("tarea")
        else:
            capacidad = evidencia.get("capacidad") or evidencia.get("tarea")
    if not isinstance(capacidad, str) or not capacidad.strip():
        raise ValueError("la evidencia no permite inferir una capacidad ausente")
    solicitud_id = "nec-" + uuid.uuid4().hex[:12]
    datos = {
        "solicitud_id": solicitud_id,
        "estado": "abierta",
        "colonia_solicitante": colonia_id,
        "capacidad": capacidad.strip(),
        "especialidades": sorted(set(especialidades or [])),
        "evidencia": evidencia,
        "umbral_objetivo": float(umbral),
    }
    publicacion = habitat.tablero.publicar("necesidad_capacidad", datos)
    habitat.evento("necesidad_capacidad_detectada", {
        "colonia": colonia_id, "solicitud": solicitud_id,
        "capacidad": capacidad.strip(), "evidencia": evidencia})
    habitat.aprender(colonia_id, {
        "tipo": "necesidad_capacidad", "solicitud": solicitud_id,
        "capacidad": capacidad.strip(), "evidencia": evidencia})
    return {"ok": True, "solicitud_id": solicitud_id,
            "publicacion": publicacion}


def descubrir_necesidades(habitat, colonia_id, especialidades=None, limite=20):
    """Descubre solicitudes ajenas compatibles con la especialidad local."""
    propias = set(especialidades or [])
    encontradas = []
    for publicacion in reversed(_publicaciones(habitat, "necesidad_capacidad")):
        datos = publicacion.get("datos") or {}
        if datos.get("estado") != "abierta" or _resuelta(habitat, datos.get("solicitud_id")):
            continue
        if datos.get("colonia_solicitante") == colonia_id:
            continue
        requeridas = set(datos.get("especialidades") or [])
        if propias and requeridas and not (propias & requeridas):
            continue
        encontradas.append(datos)
        if len(encontradas) >= limite:
            break
    habitat.evento("necesidades_descubiertas", {
        "colonia": colonia_id, "cantidad": len(encontradas)})
    return encontradas


def ofrecer_capacidad(habitat, colonia_id, solicitud_id, herramienta_id):
    """Publica una oferta solo si la herramienta existe y tiene contrato probado."""
    solicitud = None
    for publicacion in reversed(_publicaciones(habitat, "necesidad_capacidad")):
        datos = publicacion.get("datos") or {}
        if datos.get("solicitud_id") == solicitud_id and datos.get("estado") == "abierta":
            solicitud = datos
            break
    if solicitud is None or _resuelta(habitat, solicitud_id):
        return {"ok": False, "motivo": "solicitud inexistente o cerrada"}
    if solicitud.get("colonia_solicitante") == colonia_id:
        return {"ok": False, "motivo": "una colonia no puede ofertarse a sí misma"}
    herramienta = habitat.herramienta(herramienta_id)
    if herramienta is None:
        return {"ok": False, "motivo": "herramienta inexistente"}
    capacidades_locales = {item.get("id") for item in habitat.capacidades_de(colonia_id)}
    if herramienta_id not in capacidades_locales:
        return {"ok": False, "motivo": "la colonia oferente no posee esta capacidad"}
    if not _hash_valido(herramienta):
        return {"ok": False, "motivo": "el contenido de la herramienta no coincide con su hash"}
    verificacion = herramienta.verificar()
    if not verificacion.get("ok"):
        return {"ok": False, "motivo": "la herramienta no supera sus pruebas",
                "verificacion": verificacion}
    requeridos = _tokens(solicitud.get("capacidad"), solicitud.get("especialidades"))
    disponibles = _tokens(herramienta.id, herramienta.nombre, herramienta.tipo,
                           herramienta.etiquetas)
    if requeridos and not (requeridos & disponibles):
        return {"ok": False, "motivo": "la herramienta no declara compatibilidad",
                "requeridos": sorted(requeridos), "disponibles": sorted(disponibles)}
    oferta_id = "ofe-" + uuid.uuid4().hex[:12]
    datos = {
        "oferta_id": oferta_id, "solicitud_id": solicitud_id,
        "colonia_oferente": colonia_id, "colonia_solicitante": solicitud["colonia_solicitante"],
        "herramienta": herramienta.id, "hash": herramienta.hash,
        "tipo": herramienta.tipo, "etiquetas": list(herramienta.etiquetas),
        "verificacion": verificacion,
    }
    habitat.tablero.publicar("oferta_capacidad", datos)
    habitat.evento("capacidad_ofertada", datos)
    return {"ok": True, "oferta_id": oferta_id, "hash": herramienta.hash}


def evaluar_y_transferir(habitat, colonia_id, solicitud_id, oferta_id,
                         casos_holdout):
    """Valida oferta con casos independientes y transfiere solo si todos pasan."""
    if not isinstance(casos_holdout, list) or len(casos_holdout) < 2:
        raise ValueError("se requieren al menos dos casos holdout")
    solicitud = None
    for publicacion in reversed(_publicaciones(habitat, "necesidad_capacidad")):
        datos = publicacion.get("datos") or {}
        if datos.get("solicitud_id") == solicitud_id:
            solicitud = datos
            break
    oferta = None
    for publicacion in reversed(_publicaciones(habitat, "oferta_capacidad")):
        datos = publicacion.get("datos") or {}
        if datos.get("oferta_id") == oferta_id and datos.get("solicitud_id") == solicitud_id:
            oferta = datos
            break
    if solicitud is None or oferta is None or _resuelta(habitat, solicitud_id):
        return {"ok": False, "motivo": "solicitud u oferta inexistente o ya resuelta"}
    if solicitud.get("colonia_solicitante") != colonia_id:
        return {"ok": False, "motivo": "la solicitud no pertenece a esta colonia"}
    herramienta = habitat.herramienta(oferta["herramienta"])
    if (herramienta is None or herramienta.hash != oferta.get("hash")
            or not _hash_valido(herramienta)):
        return {"ok": False, "motivo": "artefacto ausente, alterado o hash distinto"}
    pruebas = []
    for indice, caso in enumerate(casos_holdout):
        ejecucion = herramienta.ejecutar(caso.get("entrada") or {})
        esperado = caso.get("salida")
        pruebas.append({"caso": caso.get("nombre", indice),
                        "ok": bool(ejecucion.ok and ejecucion.salida == esperado),
                        "esperado": esperado, "obtenido": ejecucion.salida,
                        "error": ejecucion.error})
    if not all(p["ok"] for p in pruebas):
        habitat.evento("transferencia_rechazada", {
            "colonia": colonia_id, "solicitud": solicitud_id,
            "oferta": oferta_id, "pruebas": pruebas})
        return {"ok": False, "motivo": "fallo en holdout", "pruebas": pruebas}
    instalacion = habitat.instalar(colonia_id, herramienta, origen=oferta["colonia_oferente"])
    if not instalacion.get("ok"):
        return {"ok": False, "motivo": "falló la verificación al instalar",
                "verificacion": instalacion}
    cierre = dict(solicitud)
    cierre["estado"] = "cubierta"
    cierre["oferta_aceptada"] = oferta_id
    cierre["herramienta"] = herramienta.id
    cierre["hash"] = herramienta.hash
    habitat.tablero.publicar("necesidad_resuelta", cierre)
    habitat.evento("capacidad_transferida_por_cooperacion", {
        "desde": oferta["colonia_oferente"], "hacia": colonia_id,
        "solicitud": solicitud_id, "oferta": oferta_id,
        "herramienta": herramienta.id, "hash": herramienta.hash,
        "holdout": pruebas})
    return {"ok": True, "herramienta": herramienta.id,
            "hash": herramienta.hash, "pruebas": pruebas,
            "instalacion": instalacion}


def ejecutar_y_devolver_feedback(habitat, colonia_id, herramienta_id,
                                  entrada, esperado=None):
    """Ejecuta la capacidad recibida y devuelve feedback al tablero compartido."""
    herramienta = habitat.herramienta(herramienta_id)
    if herramienta is None:
        return {"ok": False, "motivo": "herramienta inexistente"}
    ejecucion = herramienta.ejecutar(entrada or {})
    coincide = ejecucion.ok and (esperado is None or ejecucion.salida == esperado)
    resultado = {
        "ok": bool(coincide), "colonia": colonia_id,
        "herramienta": herramienta_id, "hash": herramienta.hash,
        "salida": ejecucion.salida, "esperado": esperado,
        "duracion_ms": ejecucion.duracion_ms, "error": ejecucion.error,
    }
    habitat.tablero.publicar("feedback_capacidad", resultado)
    habitat.evento("feedback_capacidad", resultado)
    habitat.aprender(colonia_id, {
        "tipo": "feedback_capacidad", "herramienta": herramienta_id,
        "ok": bool(coincide), "salida": ejecucion.salida,
        "esperado": esperado})
    return resultado
