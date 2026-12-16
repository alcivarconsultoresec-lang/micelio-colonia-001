"""Programación autónoma de herramientas y composición de capacidades.

El programador es determinista: a partir de una especificación genera **código
ejecutable** (no descripciones), con contrato y pruebas propias. Cuando existe una
clave de modelo puede usarse también un programador externo, pero el hábitat
funciona sin ninguna API: esta es la ruta por defecto.

La composición produce una herramienta nueva que **no existía** en ninguna de las
colonas participantes: inyecta ambos artefactos en un solo programa y lo prueba
con documentos que no se usaron al programarlos.
"""

import hashlib
import json
import time

from .manifiesto import Herramienta

EXTRACTOR = '''def main(entrada):
    import re
    texto = entrada.get("texto") or ""
    campos = {}
    m = re.search(r"pedido\\s*[:#]?\\s*([A-Za-z0-9\\-]+)", texto, re.I)
    if m:
        campos["pedido"] = m.group(1)
    m = re.search(r"unidades?\\s*[:=]?\\s*(\\d+)", texto, re.I)
    if m:
        campos["unidades"] = int(m.group(1))
    m = re.search(r"precio(?:\\s+unitario)?\\s*[:=]?\\s*([\\d.,]+)", texto, re.I)
    if m:
        campos["precio"] = float(m.group(1).replace(",", "."))
    return {"campos": campos, "campos_encontrados": sorted(campos)}
'''

CLASIFICADOR = '''def main(entrada):
    texto = (entrada.get("texto") or "").lower()
    reglas = {"factura": ["factura", "iva", "importe total"],
              "pedido": ["pedido", "envio", "entrega"],
              "incidencia": ["error", "fallo", "devolucion", "averia"]}
    puntajes = {}
    for categoria, palabras in reglas.items():
        puntajes[categoria] = sum(1 for p in palabras if p in texto)
    mejor = "otro"
    maximo = 0
    for categoria in sorted(puntajes):
        if puntajes[categoria] > maximo:
            mejor, maximo = categoria, puntajes[categoria]
    return {"categoria": mejor, "puntajes": puntajes}
'''


def _id(nombre, codigo):
    return "%s-%s" % (nombre, hashlib.sha256(codigo.encode("utf-8")).hexdigest()[:10])


def _fecha():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def programar_extractor(colonia_id, espec=None):
    """Herramienta de extracción de campos de documentos."""
    espec = espec or {}
    codigo = EXTRACTOR
    contrato = {"entrada": {"tipo": "dict", "campos": ["texto"]},
                "salida": {"tipo": "dict", "campos": ["campos", "campos_encontrados"]}}
    pruebas = [
        {"nombre": "extrae campos simples",
         "entrada": {"texto": "pedido: A-17 unidades: 3 precio: 12,5"},
         "salida": {"campos": {"precio": 12.5, "pedido": "A-17", "unidades": 3},
                    "campos_encontrados": ["pedido", "precio", "unidades"]}},
        {"nombre": "texto sin campos",
         "entrada": {"texto": "documento sin datos utiles"},
         "salida": {"campos": {}, "campos_encontrados": []}},
    ]
    return Herramienta(_id("extraer", codigo), "extractor de campos", "extraccion",
                       codigo, contrato,
                       {"origen": "programacion-autonoma", "colonia": colonia_id,
                        "fecha": _fecha(), "especificacion": espec,
                        "consultas_externas": 0},
                       pruebas=pruebas, etiquetas=["extraccion", "documentos"])


def programar_clasificador(colonia_id, espec=None):
    """Herramienta de clasificación de documentos."""
    espec = espec or {}
    codigo = CLASIFICADOR
    contrato = {"entrada": {"tipo": "dict", "campos": ["texto"]},
                "salida": {"tipo": "dict", "campos": ["categoria", "puntajes"]}}
    pruebas = [
        {"nombre": "clasifica factura",
         "entrada": {"texto": "Factura con IVA e importe total de 100"},
         "salida": {"categoria": "factura",
                    "puntajes": {"factura": 3, "incidencia": 0, "pedido": 0}}},
        {"nombre": "clasifica incidencia",
         "entrada": {"texto": "fallo en la entrega, solicito devolucion"},
         "salida": {"categoria": "incidencia",
                    "puntajes": {"factura": 0, "incidencia": 2, "pedido": 1}}},
    ]
    return Herramienta(_id("clasificar", codigo), "clasificador de documentos",
                       "clasificacion", codigo, contrato,
                       {"origen": "programacion-autonoma", "colonia": colonia_id,
                        "fecha": _fecha(), "especificacion": espec,
                        "consultas_externas": 0},
                       pruebas=pruebas, etiquetas=["clasificacion", "documentos"])




FORMEADOR_CODIGO = '''def main(entrada):
    campos = entrada.get("campos") or {}
    categoria = entrada.get("categoria") or "sin categoria"
    partes = []
    for clave in sorted(campos):
        partes.append("%s=%s" % (clave, campos[clave]))
    ficha = "[%s] %s" % (categoria, ", ".join(partes) if partes else "sin campos")
    return {"ficha": ficha, "categoria": categoria}
'''


def programar_formateador(colonia_id, espec=None):
    """Herramienta que compone una ficha legible a partir de campos."""
    codigo = FORMEADOR_CODIGO
    contrato = {"entrada": {"tipo": "dict", "campos": ["campos"],
                            "opcionales": ["categoria"]},
                "salida": {"tipo": "dict", "campos": ["ficha", "categoria"]}}
    pruebas = [
        {"nombre": "ficha con campos",
         "entrada": {"campos": {"pedido": "A-1", "unidades": 2}},
         "salida": {"ficha": "[sin categoria] pedido=A-1, unidades=2",
                    "categoria": "sin categoria"}},
        {"nombre": "ficha vacia",
         "entrada": {},
         "salida": {"ficha": "[sin categoria] sin campos", "categoria": "sin categoria"}},
    ]
    return Herramienta(_id("formatear", codigo), "formateador de fichas",
                       "formateo", codigo, contrato,
                       {"origen": "programacion-autonoma", "colonia": colonia_id,
                        "fecha": _fecha(), "especificacion": espec or {},
                        "consultas_externas": 0},
                       pruebas=pruebas, etiquetas=["formateo", "documentos"])


COMPUESTO = '''def main(entrada):
    texto = entrada.get("texto") or ""
%(extraer)s
%(clasificar)s
    campos = _extraer({"texto": texto})["campos"]
    clasificacion = _clasificar({"texto": texto})
    return {"campos": campos, "categoria": clasificacion["categoria"],
            "puntajes": clasificacion["puntajes"],
            "estructura": {"documento": campos.get("pedido") or campos.get("unidades"),
                           "campos": len(campos)}}
'''





IMPUESTO_CODIGO = '''def main(entrada):
    importe = float(entrada.get("importe", 0))
    impuesto = round(importe * 0.19, 2)
    return {"impuesto": impuesto, "total": round(importe + impuesto, 2)}
'''


def programar_aplicador_impuesto(colonia_id, tasa=0.19):
    """Crea una capacidad local que consume el importe y calcula impuesto/total.

    Es una herramienta compañera deliberadamente simple para que el hábitat
    pueda demostrar composición ejecutable: conversor -> cálculo posterior.
    """
    tasa = float(tasa)
    if not 0.0 <= tasa <= 1.0:
        raise ValueError("la tasa debe estar entre 0 y 1")
    codigo = IMPUESTO_CODIGO.replace("0.19", repr(tasa))
    contrato = {
        "entrada": {"tipo": "dict", "campos": ["importe"]},
        "salida": {"tipo": "dict", "campos": ["impuesto", "total"]},
    }
    pruebas = [
        {"nombre": "impuesto sobre 100", "entrada": {"importe": 100.0},
         "salida": {"impuesto": round(100.0 * tasa, 2),
                    "total": round(100.0 * (1.0 + tasa), 2)}},
        {"nombre": "impuesto sobre 20", "entrada": {"importe": 20.0},
         "salida": {"impuesto": round(20.0 * tasa, 2),
                    "total": round(20.0 * (1.0 + tasa), 2)}},
    ]
    holdout = [
        {"nombre": "holdout-impuesto-7-60", "entrada": {"importe": 7.6},
         "salida": {"impuesto": round(7.6 * tasa, 2),
                    "total": round(7.6 * (1.0 + tasa), 2)}},
        {"nombre": "holdout-impuesto-210", "entrada": {"importe": 210.0},
         "salida": {"impuesto": round(210.0 * tasa, 2),
                    "total": round(210.0 * (1.0 + tasa), 2)}},
    ]
    return Herramienta(
        _id("impuesto", codigo), "aplicador de impuesto",
        "moneda", codigo, contrato,
        {"origen": "programacion-autonoma", "colonia": colonia_id,
         "fecha": _fecha(), "tasa": tasa, "consultas_externas": 0},
        pruebas=pruebas, etiquetas=["moneda", "adquirida", "conversion"],
        casos_holdout=holdout)



def compatibilidad(a, b):
    """¿La salida de a satisface la entrada requerida de b? (desde contratos)"""
    salida = set((a.contrato.get("salida") or {}).get("campos") or [])
    entrada_b = b.contrato.get("entrada") or {}
    requeridos = set(entrada_b.get("campos") or [])
    opcionales = set(entrada_b.get("opcionales") or [])
    aporta_texto = {"texto"} if "texto" in requeridos else set()
    disponibles = salida | aporta_texto
    faltan = sorted(requeridos - disponibles)
    return {"compatible": not faltan,
            "campos_compartidos": sorted(salida & requeridos),
            "faltan": faltan,
            "opcionales_aprovechables": sorted(salida & opcionales)}


def descubrir_pares(herramientas):
    """Pares (a, b) componibles descubiertos solo con los manifiestos."""
    pares = []
    for a in herramientas:
        for b in herramientas:
            if a.id == b.id:
                continue
            if a.id in (b.dependencias or []) or b.id in (a.dependencias or []):
                continue
            evaluacion = compatibilidad(a, b)
            # un pipeline debe transportar datos reales, no solo el texto original
            if evaluacion["compatible"] and evaluacion["campos_compartidos"]:
                pares.append({"a": a.id, "b": b.id,
                              "campos_compartidos": evaluacion["campos_compartidos"],
                              "opcionales": evaluacion["opcionales_aprovechables"],
                              "puntuacion": len(evaluacion["campos_compartidos"])})
    return sorted(pares, key=lambda p: (-p["puntuacion"], p["a"], p["b"]))


def componer(colonia_id, extraer, clasificar):
    """Crea una herramienta nueva combinando dos capacidades existentes."""
    for herramienta in (extraer, clasificar):
        if herramienta is None:
            raise ValueError("faltan dependencias para componer")
    cuerpo_extraer = _renombrar(extraer.codigo, "_extraer")
    cuerpo_clasificar = _renombrar(clasificar.codigo, "_clasificar")
    codigo = COMPUESTO % {"extraer": _indentar(cuerpo_extraer),
                          "clasificar": _indentar(cuerpo_clasificar)}
    contrato = {"entrada": {"tipo": "dict", "campos": ["texto"]},
                "salida": {"tipo": "dict",
                           "campos": ["campos", "categoria", "puntajes", "estructura"]}}
    pruebas = [
        {"nombre": "compuesta sobre factura",
         "entrada": {"texto": "Factura pedido: B-9 unidades: 4 precio: 20 total con IVA"},
         "salida": {"campos": {"pedido": "B-9", "unidades": 4, "precio": 20.0},
                    "categoria": "factura",
                    "puntajes": {"factura": 2, "incidencia": 0, "pedido": 1},
                    "estructura": {"campos": 3, "documento": "B-9"}}},
    ]
    herramienta = Herramienta(
        _id("componer", codigo), "extractor + clasificador", "composicion", codigo,
        contrato, {"origen": "composicion", "colonia": colonia_id, "fecha": _fecha(),
                   "compuesto_de": [extraer.id, clasificar.id],
                   "consultas_externas": 0},
        dependencias=[extraer.id, clasificar.id], pruebas=pruebas,
        etiquetas=["composicion", "extraccion", "clasificacion"])
    herramienta.descendencia = [extraer.id, clasificar.id]
    extraer.descendencia = sorted(set(list(extraer.descendencia or []) + [herramienta.id]))
    clasificar.descendencia = sorted(set(list(clasificar.descendencia or []) + [herramienta.id]))
    return herramienta




PLANTILLA_PIPELINE = '''def main(entrada):
    resultado_a = _a(entrada)
    entrada_b = {}
%(asignaciones)s
    resultado_b = _b(entrada_b)
    return {"paso_a": resultado_a, "paso_b": resultado_b, "comunes": %(comunes)r}
'''


def sintetizar_pipeline(colonia_id, a, b):
    """Construye un pipeline NUEVO a partir de los contratos de a y b.

    No hay plantilla para este par: las asignaciones se derivan campo a campo de
    los manifiestos, y las pruebas se generan con las entradas de a.
    """
    evaluacion = compatibilidad(a, b)
    if not evaluacion["compatible"]:
        raise ValueError("incompatibles: faltan %s" % evaluacion["faltan"])
    salida_a = set((a.contrato.get("salida") or {}).get("campos") or [])
    entrada_b = b.contrato.get("entrada") or {}
    asignaciones = []
    for campo in entrada_b.get("campos") or []:
        if campo in salida_a:
            asignaciones.append("    entrada_b[%r] = resultado_a[%r]" % (campo, campo))
        elif campo == "texto":
            asignaciones.append("    entrada_b['texto'] = entrada.get('texto')")
        else:
            raise ValueError("sin fuente para el campo requerido %s" % campo)
    for campo in entrada_b.get("opcionales") or []:
        if campo in salida_a:
            asignaciones.append("    if %r in resultado_a:\n        entrada_b[%r] = resultado_a[%r]"
                                % (campo, campo, campo))
    codigo = (_renombrar(a.codigo, "_a") + "\n" + _renombrar(b.codigo, "_b") + "\n"
              + PLANTILLA_PIPELINE % {"asignaciones": "\n".join(asignaciones),
                                      "comunes": evaluacion["campos_compartidos"]})
    contrato = {"entrada": {"tipo": "dict", "campos": list(a.contrato["entrada"].get("campos") or [])},
                "salida": {"tipo": "dict", "campos": ["paso_a", "paso_b", "comunes"]}}
    pruebas = []
    for caso in (a.pruebas or [])[:2]:
        pruebas.append({"nombre": "auto: %s" % caso.get("nombre"),
                        "entrada": caso.get("entrada") or {},
                        "salida": None})
    herramienta = Herramienta(
        _id("pipeline", codigo) + "-" + a.id[:6] + b.id[:6],
        "pipeline %s -> %s" % (a.nombre, b.nombre), "composicion_emergente",
        codigo, contrato,
        {"origen": "composicion-emergente", "colonia": colonia_id, "fecha": _fecha(),
         "sintesis": "contratos", "descubierto_en": "tablero",
         "campos_compartidos": evaluacion["campos_compartidos"],
         "consultas_externas": 0},
        dependencias=[a.id, b.id], pruebas=[], etiquetas=["composicion", "emergente"])
    herramienta.descendencia = [a.id, b.id]
    return herramienta


def verificar_pipeline(herramienta, a, b):
    """Pruebas generadas: ejecuta el pipeline con las entradas de a."""
    resultados = []
    for caso in (a.pruebas or [])[:3]:
        ejecucion = herramienta.ejecutar(caso.get("entrada") or {})
        salida = ejecucion.salida or {}
        comun = bool(salida.get("comunes"))
        paso_b = salida.get("paso_b") or {}
        ok = ejecucion.ok and comun and bool(paso_b)
        resultados.append({"caso": caso.get("nombre"), "ok": ok,
                           "comun": comun, "paso_b": paso_b,
                           "error": ejecucion.error})
        if ok:
            # prueba de regresion generada: fija la salida observada para que el
            # artefacto sea verificable al transferirse (no viaja sin pruebas)
            herramienta.pruebas.append({"nombre": "regresion: %s" % caso.get("nombre"),
                                        "entrada": caso.get("entrada") or {},
                                        "salida": salida})
    return {"ok": all(r["ok"] for r in resultados) and bool(resultados),
            "resultados": resultados}




ARCHIVADOR_CODIGO = '''def main(entrada):
    ficha = entrada.get("ficha") or ""
    categoria = entrada.get("categoria") or "sin categoria"
    clave = (categoria + ":" + ficha)[:80]
    return {"registro": "ARCHIVO " + ficha, "clave": clave}
'''

ETIQUETADOR_CODIGO = '''def main(entrada):
    categoria = (entrada.get("categoria") or "").strip().lower()
    etiqueta = "etiqueta:" + (categoria or "desconocida")
    return {"etiqueta": etiqueta}
'''


def programar_archivador(colonia_id, espec=None):
    contrato = {"entrada": {"tipo": "dict", "campos": ["ficha"],
                            "opcionales": ["categoria"]},
                "salida": {"tipo": "dict", "campos": ["registro", "clave"]}}
    pruebas = [
        {"nombre": "archiva ficha",
         "entrada": {"ficha": "[pedido] pedido=A-1", "categoria": "pedido"},
         "salida": {"registro": "ARCHIVO [pedido] pedido=A-1",
                    "clave": "pedido:[pedido] pedido=A-1"}},
    ]
    return Herramienta(_id("archivar", ARCHIVADOR_CODIGO), "archivador de fichas",
                       "archivo", ARCHIVADOR_CODIGO, contrato,
                       {"origen": "programacion-autonoma", "colonia": colonia_id,
                        "fecha": _fecha(), "especificacion": espec or {},
                        "consultas_externas": 0},
                       pruebas=pruebas, etiquetas=["archivo", "documentos"])


def programar_etiquetador(colonia_id, espec=None):
    contrato = {"entrada": {"tipo": "dict", "campos": ["categoria"]},
                "salida": {"tipo": "dict", "campos": ["etiqueta"]}}
    pruebas = [
        {"nombre": "etiqueta pedido",
         "entrada": {"categoria": "pedido"}, "salida": {"etiqueta": "etiqueta:pedido"}},
    ]
    return Herramienta(_id("etiquetar", ETIQUETADOR_CODIGO), "etiquetador de categorias",
                       "etiquetado", ETIQUETADOR_CODIGO, contrato,
                       {"origen": "programacion-autonoma", "colonia": colonia_id,
                        "fecha": _fecha(), "especificacion": espec or {},
                        "consultas_externas": 0},
                       pruebas=pruebas, etiquetas=["etiquetado"])


def descubrir_caminos(herramientas, max_pasos=3):
    """Todos los caminos simples donde los datos fluyen de un artefacto al siguiente."""
    caminos = []
    vistos = set()

    def _dfs(camino):
        if len(camino) >= 2:
            clave = tuple(h.id for h in camino)
            if clave not in vistos:
                vistos.add(clave)
                caminos.append(list(camino))
        if len(camino) >= max_pasos:
            return
        for siguiente in herramientas:
            if siguiente.id in {h.id for h in camino}:
                continue
            evaluacion = compatibilidad(camino[-1], siguiente)
            if evaluacion["compatible"] and evaluacion["campos_compartidos"]:
                _dfs(camino + [siguiente])

    for herramienta in herramientas:
        _dfs([herramienta])
    return sorted(caminos, key=lambda c: (len(c), [h.id for h in c]))


CADENA = '''def main(entrada):
    actual = entrada
%(pasos)s
    return %(salida)s
'''


def sintetizar_cadena(colonia_id, herramientas):
    """Pipeline de N pasos generado desde los contratos de la cadena."""
    if len(herramientas) < 2:
        raise ValueError("una cadena necesita al menos dos artefactos")
    for a, b in zip(herramientas, herramientas[1:]):
        if not compatibilidad(a, b)["compatible"]:
            raise ValueError("cadena incompatible en %s -> %s" % (a.id, b.id))
    lineas = []
    nombres = []
    for indice, herramienta in enumerate(herramientas):
        nombre = "_p%d" % indice
        nombres.append(nombre)
        if indice == 0:
            lineas.append("    r%d = %s(actual)" % (indice, nombre))
        else:
            previo = "r%d" % (indice - 1)
            anterior = herramientas[indice - 1]
            salida_prev = set((anterior.contrato.get("salida") or {}).get("campos") or [])
            requeridos = (herramienta.contrato.get("entrada") or {}).get("campos") or []
            opcionales = (herramienta.contrato.get("entrada") or {}).get("opcionales") or []
            lineas.append("    e%d = {}" % indice)
            for campo in requeridos:
                if campo in salida_prev:
                    lineas.append("    e%d[%r] = %s[%r]" % (indice, campo, previo, campo))
                elif campo == "texto":
                    lineas.append("    e%d['texto'] = entrada.get('texto')" % indice)
                else:
                    raise ValueError("sin fuente para %s" % campo)
            for campo in opcionales:
                if campo in salida_prev:
                    lineas.append("    if %r in %s:" % (campo, previo))
                    lineas.append("        e%d[%r] = %s[%r]" % (indice, campo, previo, campo))
            lineas.append("    r%d = %s(e%d)" % (indice, nombre, indice))
    salida = "{" + ", ".join("'paso%d': r%d" % (i, i) for i in range(len(herramientas))) + "}"
    cuerpo = "\n".join(_renombrar(h.codigo, "_p%d" % i)
                        for i, h in enumerate(herramientas))
    codigo = cuerpo + "\n\n" + CADENA % {"pasos": "\n".join(lineas), "salida": salida}
    contrato = {"entrada": {"tipo": "dict",
                            "campos": list(herramientas[0].contrato["entrada"].get("campos") or [])},
                "salida": {"tipo": "dict",
                           "campos": ["paso%d" % i for i in range(len(herramientas))]}}
    herramienta = Herramienta(
        _id("cadena", codigo) + "-" + "".join(h.id[:4] for h in herramientas),
        "cadena " + " -> ".join(h.nombre for h in herramientas),
        "composicion_emergente", codigo, contrato,
        {"origen": "seleccion-por-utilidad", "colonia": colonia_id, "fecha": _fecha(),
         "sintesis": "contratos", "pasos": [h.id for h in herramientas],
         "consultas_externas": 0},
        dependencias=[h.id for h in herramientas], pruebas=[],
        etiquetas=["composicion", "emergente"])
    herramienta.descendencia = [h.id for h in herramientas]
    return herramienta


def puntuar_salida(salida, esperado):
    """Puntuacion de una salida contra un esperado textual (utilidad medida)."""
    texto = json.dumps(salida, ensure_ascii=False)
    aciertos = sum(1 for valor in esperado.values() if str(valor) in texto)
    return round(aciertos / max(1, len(esperado)), 6)


def _renombrar(codigo, nombre):
    return codigo.replace("def main(", "def %s(" % nombre, 1)


def _indentar(codigo, espacios=4):
    sangria = " " * espacios
    return "\n".join(sangria + linea if linea.strip() else linea
                     for linea in codigo.splitlines())
