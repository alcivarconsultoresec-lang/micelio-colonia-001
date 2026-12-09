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


def _renombrar(codigo, nombre):
    return codigo.replace("def main(", "def %s(" % nombre, 1)


def _indentar(codigo, espacios=4):
    sangria = " " * espacios
    return "\n".join(sangria + linea if linea.strip() else linea
                     for linea in codigo.splitlines())
