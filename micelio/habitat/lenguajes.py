"""Puente entre microlenguajes y el hábitat persistente de MICELIO.

Las publicaciones se anuncian en el tablero compartido. La colonia receptora
descubre ofertas sin conocer el ID de la emisora, valida el paquete y conserva
su copia en su propio directorio para reutilizarla tras reiniciar el hábitat.
"""
import json
import os

from .microlenguaje import Microlenguaje


def publicar(habitat, colonia_id, lenguaje, metadatos=None):
    if not isinstance(lenguaje, Microlenguaje):
        lenguaje = Microlenguaje.cargar(lenguaje)
    paquete = lenguaje.exportar()
    anuncio = {
        "language_id": paquete["language_id"],
        "version": paquete["version"],
        "fingerprint": lenguaje.fingerprint,
        "colonia": colonia_id,
        "schema_version": paquete["schema_version"],
        "reglas": len(paquete["rules"]),
        "proposito": paquete.get("purpose", ""),
        "paquete": paquete,
        "metadatos": metadatos or {},
    }
    publicacion = habitat.tablero.publicar("microlenguaje", anuncio)
    habitat.evento("microlenguaje_publicado", {
        "colonia": colonia_id,
        "language_id": paquete["language_id"],
        "fingerprint": lenguaje.fingerprint,
    })
    return {
        "ok": True,
        "language_id": paquete["language_id"],
        "fingerprint": lenguaje.fingerprint,
        "publicacion": publicacion,
    }


def descubrir(habitat, colonia_id, consulta=None, limite=20):
    """Busca anuncios compartidos sin recibir la identidad de la colonia emisora."""
    terminos = [x.lower() for x in (consulta or "").split() if x]
    encontrados = []
    for publicacion in reversed(habitat.tablero.todo(limite=1000)):
        if publicacion.get("tipo") != "microlenguaje":
            continue
        datos = publicacion.get("datos") or {}
        texto = json.dumps({
            "language_id": datos.get("language_id"),
            "proposito": datos.get("proposito"),
            "reglas": datos.get("reglas"),
        }, ensure_ascii=False).lower()
        if terminos and not all(t in texto for t in terminos):
            continue
        encontrados.append({
            "language_id": datos.get("language_id"),
            "version": datos.get("version"),
            "fingerprint": datos.get("fingerprint"),
            "colonia_emisora": datos.get("colonia"),
            "extension_of": (datos.get("metadatos") or {}).get("extension_of"),
            "publicacion": publicacion,
        })
        if len(encontrados) >= limite:
            break
    habitat.evento("microlenguajes_descubiertos", {
        "colonia": colonia_id, "consulta": consulta or "",
        "cantidad": len(encontrados),
    })
    return encontrados


def importar(habitat, colonia_id, descubrimiento):
    publicacion = descubrimiento.get("publicacion") or {}
    datos = publicacion.get("datos") or {}
    paquete = datos.get("paquete")
    lenguaje = Microlenguaje.cargar(paquete)
    if lenguaje.fingerprint != descubrimiento.get("fingerprint"):
        raise ValueError("la huella descubierta no coincide con el paquete")
    directorio = os.path.join(
        habitat._dir_colonia(colonia_id), "lenguajes"
    )
    os.makedirs(directorio, exist_ok=True)
    ruta = os.path.join(directorio, lenguaje.fingerprint + ".json")
    temporal = ruta + ".tmp"
    with open(temporal, "w", encoding="utf-8") as handle:
        json.dump(lenguaje.exportar(), handle, ensure_ascii=False, indent=2)
    os.replace(temporal, ruta)

    memoria = habitat._memoria(colonia_id)
    memoria.setdefault("lenguajes", []).append({
        "language_id": lenguaje.package["language_id"],
        "version": lenguaje.package["version"],
        "fingerprint": lenguaje.fingerprint,
        "origen": datos.get("colonia"),
        "verificado": True,
    })
    habitat._guardar_memoria(colonia_id, memoria)
    habitat.evento("microlenguaje_importado", {
        "colonia": colonia_id,
        "language_id": lenguaje.package["language_id"],
        "fingerprint": lenguaje.fingerprint,
        "origen": datos.get("colonia"),
        "verificado": True,
    })
    return {
        "ok": True,
        "language_id": lenguaje.package["language_id"],
        "fingerprint": lenguaje.fingerprint,
        "ruta": ruta,
        "origen": datos.get("colonia"),
    }


def cargar(habitat, colonia_id, fingerprint):
    ruta = os.path.join(
        habitat._dir_colonia(colonia_id), "lenguajes", fingerprint + ".json"
    )
    with open(ruta, "r", encoding="utf-8") as handle:
        lenguaje = Microlenguaje.cargar(json.load(handle))
    if lenguaje.fingerprint != fingerprint:
        raise ValueError("la huella persistida no coincide")
    return lenguaje


def ejecutar(habitat, colonia_id, fingerprint, contexto):
    lenguaje = cargar(habitat, colonia_id, fingerprint)
    resultado = lenguaje.ejecutar(contexto)
    habitat.aprender(colonia_id, {
        "tipo": "microlenguaje_ejecutado",
        "language_id": lenguaje.package["language_id"],
        "fingerprint": fingerprint,
        "resultado": resultado,
    })
    habitat.evento("microlenguaje_ejecutado", {
        "colonia": colonia_id,
        "language_id": lenguaje.package["language_id"],
        "fingerprint": fingerprint,
        "resultado": resultado,
    })
    return resultado



def proponer_extension(habitat, colonia_id, huella_base, paquete_candidato,
                       casos_validacion):
    """Valida una extensión compatible antes de anunciarla al resto del hábitat.

    La colonia debe tener importado el lenguaje base. La extensión conserva
    reglas y programa anteriores, aumenta versión y añade al menos una regla
    y un paso. Los casos de validación los aporta el entorno evaluador, no el
    paquete candidato.
    """
    base = cargar(habitat, colonia_id, huella_base)
    candidata = Microlenguaje.cargar(paquete_candidato)
    bp, cp = base.package, candidata.package

    if cp["language_id"] != bp["language_id"]:
        raise ValueError("la extensión debe conservar language_id")
    if cp["version"] != bp["version"] + 1:
        raise ValueError("la versión debe avanzar exactamente una unidad")
    for nombre, regla in bp["rules"].items():
        if cp["rules"].get(nombre) != regla:
            raise ValueError("la extensión no puede alterar reglas existentes")
    if len(cp["rules"]) <= len(bp["rules"]):
        raise ValueError("la extensión debe añadir al menos una regla")
    if cp["program"][:len(bp["program"])] != bp["program"]:
        raise ValueError("la extensión debe conservar el programa anterior")
    pasos_nuevos = cp["program"][len(bp["program"]):]
    reglas_nuevas = set(cp["rules"]) - set(bp["rules"])
    if not pasos_nuevos or not any(
            paso.get("rule") in reglas_nuevas for paso in pasos_nuevos):
        raise ValueError("los pasos nuevos deben utilizar una regla nueva")
    if not isinstance(casos_validacion, list) or len(casos_validacion) < 2:
        raise ValueError("se requieren al menos dos casos externos de validación")

    resultados = []
    for indice, caso in enumerate(casos_validacion):
        if not isinstance(caso, dict) or not isinstance(caso.get("contexto"), dict):
            raise ValueError("caso de validación mal formado: %s" % indice)
        if "esperado" not in caso:
            raise ValueError("falta resultado esperado en caso %s" % indice)
        obtenido = candidata.ejecutar(caso["contexto"])
        if obtenido != caso["esperado"]:
            raise ValueError(
                "falló validación %s: esperado %r, obtenido %r"
                % (indice, caso["esperado"], obtenido)
            )
        resultados.append({"caso": indice, "esperado": caso["esperado"],
                           "obtenido": obtenido, "ok": True})

    metadatos = {
        "extension_of": huella_base,
        "tipo": "extension_validada",
        "casos_superados": len(resultados),
    }
    publicacion = publicar(habitat, colonia_id, candidata, metadatos)
    habitat.aprender(colonia_id, {
        "tipo": "extension_microlenguaje_validada",
        "language_id": cp["language_id"],
        "version": cp["version"],
        "fingerprint": candidata.fingerprint,
        "extension_of": huella_base,
        "casos_superados": len(resultados),
    })
    habitat.evento("microlenguaje_extension_validada", {
        "colonia": colonia_id,
        "language_id": cp["language_id"],
        "fingerprint": candidata.fingerprint,
        "extension_of": huella_base,
        "casos_superados": len(resultados),
    })
    return {
        "ok": True,
        "language_id": cp["language_id"],
        "version": cp["version"],
        "fingerprint": candidata.fingerprint,
        "extension_of": huella_base,
        "casos_superados": len(resultados),
        "resultados": resultados,
        "publicacion": publicacion["publicacion"],
    }



def inferir_extension_redondeo(habitat, colonia_id, huella_base,
                              ejemplos, casos_validacion):
    """Infere una extensión de redondeo a partir de ejemplos y holdout.

    La colonia no recibe el operador/dígitos a añadir: compara la salida de su
    lenguaje base con los resultados objetivo y busca una precisión única entre
    0 y 8 decimales. La extensión solo se publica si además supera casos
    separados de validación.
    """
    from decimal import Decimal, ROUND_HALF_UP

    base = cargar(habitat, colonia_id, huella_base)
    if not isinstance(ejemplos, list) or len(ejemplos) < 2:
        raise ValueError("se requieren al menos dos ejemplos para inferir")
    candidatos = []
    for digits in range(9):
        quantum = Decimal("1").scaleb(-digits)
        coincide = True
        for ejemplo in ejemplos:
            if (not isinstance(ejemplo, dict)
                    or not isinstance(ejemplo.get("contexto"), dict)
                    or "esperado" not in ejemplo):
                raise ValueError("ejemplo de inferencia mal formado")
            salida_base = base.ejecutar(ejemplo["contexto"])
            try:
                redondeada = Decimal(str(salida_base)).quantize(
                    quantum, rounding=ROUND_HALF_UP)
                esperado = Decimal(str(ejemplo["esperado"]))
            except Exception:
                coincide = False
                break
            if redondeada != esperado:
                coincide = False
                break
        if coincide:
            candidatos.append(digits)

    if len(candidatos) != 1:
        raise ValueError(
            "no se infirió una precisión única; candidatas=%s" % candidatos
        )
    digits = candidatos[0]
    paquete = json.loads(json.dumps(base.package, ensure_ascii=False))
    paquete["version"] = base.package["version"] + 1
    alias = "round_%s" % digits
    while alias in paquete["rules"]:
        alias = "_" + alias
    paquete["rules"][alias] = {"opcode": "round"}
    paquete["program"].append({
        "rule": alias, "args": {"digits": digits}
    })

    resultado = proponer_extension(
        habitat, colonia_id, huella_base, paquete, casos_validacion)
    resultado["inferencia"] = {
        "operador": "round",
        "decimales": digits,
        "ejemplos_usados": len(ejemplos),
        "casos_holdout_superados": len(casos_validacion),
    }
    habitat.evento("microlenguaje_extension_inferida", {
        "colonia": colonia_id,
        "language_id": resultado["language_id"],
        "fingerprint": resultado["fingerprint"],
        "operador": "round",
        "decimales": digits,
        "ejemplos_usados": len(ejemplos),
        "casos_holdout_superados": len(casos_validacion),
    })
    return resultado
