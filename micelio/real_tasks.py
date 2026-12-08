"""Banco de tareas reales con grader determinista (MICELIO v4).

Motivación: el defecto central del proyecto original fue que el *fitness* no
medía calidad de la salida. Aquí las tareas tienen **respuesta conocida
calculada localmente** y el grader es una función pura: si el modelo no acierta,
baja la nota; no hay bonos por proveedor ni por haber llamado a la IA.

El banco es generado por semilla. Eso permite tener dos conjuntos disjuntos:

* ``dev``   — semilla fija, se usa para evolucionar.
* ``holdout`` — otra semilla, se usa para comprobar si lo aprendido generaliza.

Una batería completa se responde en **una sola llamada** al modelo (una lista de
ítems), lo que mantiene el coste en cero y el número de peticiones bajo.
"""

import json
import random
import re

WEIGHTS = {"aritmetica": 0.55, "extraccion": 0.25, "clasificacion": 0.20}


# --------------------------------------------------------------------------
# Generación de ítems (respuesta calculada aquí, no por el modelo)
# --------------------------------------------------------------------------
def _arith_items(rng, count):
    items = []
    for index in range(count):
        a = rng.randint(12, 240)
        b = rng.randint(3, 90)
        c = rng.randint(2, 9)
        kind = index % 3
        if kind == 0:
            enunciado = "Un almacén recibe %d cajas y despacha %d. Luego multiplica lo que queda por %d. ¿Cuántas cajas hay al final?" % (a, b, c)
            valor = (a - b) * c
        elif kind == 1:
            enunciado = "Un lote cuesta %d monedas. Se compran %d lotes y se aplica un descuento de %d monedas por lote. ¿Cuánto se paga?" % (a, c, b)
            valor = (a - b) * c
        else:
            enunciado = "Hay %d litros repartidos en bidones de %d litros; se desechan %d bidones. ¿Cuántos litros quedan?" % (a * c, c, b)
            valor = (a * c) - (b * c)
        items.append({
            "id": "A%d" % (index + 1),
            "enunciado": enunciado,
            "esperado": int(valor),
        })
    return items


def _extract_items(rng, count):
    pedidos = ["PED-71", "PED-204", "PED-355", "PED-418", "PED-590"]
    items = []
    for index in range(count):
        pedido = pedidos[(rng.randint(0, len(pedidos) - 1) + index) % len(pedidos)]
        unidades = rng.randint(4, 96)
        precio = round(rng.uniform(1.25, 19.75), 2)
        texto = ("Registro de despacho: el pedido %s contiene %d unidades a un precio "
                 "unitario de %.2f USD. El cliente confirmó la entrega." % (pedido, unidades, precio))
        items.append({
            "id": "E%d" % (index + 1),
            "texto": texto,
            "esperado": {"pedido": pedido, "unidades": unidades, "precio": precio},
        })
    return items


def _classify_items(rng, count):
    reglas = ("Reglas de clasificación: si el mensaje contiene 'urgente' o 'hoy' se "
              "clasifica PRIORIDAD_ALTA; si contiene 'semanal' o 'planificado' se "
              "clasifica PRIORIDAD_BAJA; en cualquier otro caso se clasifica NORMAL.")
    base = [
        ("Entrega urgente de insumos", "PRIORIDAD_ALTA"),
        ("Revisión semanal del inventario", "PRIORIDAD_BAJA"),
        ("Actualización de la ficha del cliente", "NORMAL"),
        ("Se necesita hoy el repuesto", "PRIORIDAD_ALTA"),
        ("Mantenimiento planificado del equipo", "PRIORIDAD_BAJA"),
        ("Enviar el resumen de agosto", "NORMAL"),
        ("Despacho urgente para el turno de noche", "PRIORIDAD_ALTA"),
        ("Repaso semanal de indicadores", "PRIORIDAD_BAJA"),
    ]
    rng.shuffle(base)
    items = [{"id": "C%d" % (i + 1), "texto": t, "esperado": e} for i, (t, e) in enumerate(base[:count])]
    return items, reglas


def build_battery(seed=7, arith=4, extract=2, classify=3):
    """Construye una batería determinista y devuelve (bateria, prompt)."""
    rng = random.Random(seed)
    aritmetica = _arith_items(rng, arith)
    extraccion = _extract_items(rng, extract)
    clasificacion, reglas = _classify_items(rng, classify)

    lineas = [
        "Eres evaluado. Responde SOLO con un objeto JSON válido, sin markdown, sin texto extra.",
        'Formato exacto: {"aritmetica": [n1, n2, ...], "extraccion": [{"pedido": "...", "unidades": N, "precio": N}, ...], "clasificacion": ["...", ...]}',
        "",
        "ARITMÉTICA (responde el número final de cada problema, en orden):",
    ]
    for item in aritmetica:
        lineas.append("%s) %s" % (item["id"], item["enunciado"]))
    lineas.append("")
    lineas.append("EXTRACCIÓN (devuelve pedido, unidades y precio de cada registro, en orden):")
    for item in extraccion:
        lineas.append("%s) %s" % (item["id"], item["texto"]))
    lineas.append("")
    lineas.append(reglas)
    lineas.append("CLASIFICACIÓN (devuelve la etiqueta de cada mensaje, en orden):")
    for item in clasificacion:
        lineas.append("%s) %s" % (item["id"], item["texto"]))

    bateria = {
        "seed": seed,
        "aritmetica": aritmetica,
        "extraccion": extraccion,
        "clasificacion": clasificacion,
        "reglas": reglas,
    }
    return bateria, "\n".join(lineas)


# --------------------------------------------------------------------------
# Grader determinista
# --------------------------------------------------------------------------
def _strip_fences(text):
    text = (text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z0-9]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def parse_response(text):
    """Extrae el JSON de la respuesta. Devuelve (objeto, error)."""
    cleaned = _strip_fences(text)
    try:
        return json.loads(cleaned), None
    except json.JSONDecodeError:
        pass
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start >= 0 and end > start:
        try:
            return json.loads(cleaned[start:end + 1]), None
        except json.JSONDecodeError as error:
            return None, "json invalido: %s" % error
    return None, "no hay objeto JSON en la respuesta"


def _as_number(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        match = re.search(r"-?\d+(?:[.,]\d+)?", value.replace(",", "."))
        if match:
            try:
                return float(match.group(0))
            except ValueError:
                return None
    return None


def _num_equal(a, b, tol=1e-6):
    na, nb = _as_number(a), _as_number(b)
    return na is not None and nb is not None and abs(na - nb) <= tol


def _text_equal(a, b):
    return str(a or "").strip().lower() == str(b or "").strip().lower()


def grade(bateria, response_text):
    """Puntúa la respuesta contra la batería. Devuelve dict con desglose."""
    data, error = parse_response(response_text)
    if data is None:
        return {"score": 0.0, "error": error, "detalle": {}, "items_ok": 0, "items_total": 0}

    def get_list(key):
        value = data.get(key)
        return value if isinstance(value, list) else []

    aritmetica = get_list("aritmetica")
    ok_arith = 0
    for index, item in enumerate(bateria["aritmetica"]):
        answer = aritmetica[index] if index < len(aritmetica) else None
        if _num_equal(answer, item["esperado"]):
            ok_arith += 1

    extraccion = get_list("extraccion")
    ok_extract = 0
    for index, item in enumerate(bateria["extraccion"]):
        answer = extraccion[index] if index < len(extraccion) else None
        esperado = item["esperado"]
        if not isinstance(answer, dict):
            continue
        pedido_ok = _text_equal(answer.get("pedido"), esperado["pedido"])
        unidades_ok = _num_equal(answer.get("unidades"), esperado["unidades"])
        precio_ok = _num_equal(answer.get("precio"), esperado["precio"])
        if pedido_ok and unidades_ok and precio_ok:
            ok_extract += 1

    clasificacion = get_list("clasificacion")
    ok_class = 0
    for index, item in enumerate(bateria["clasificacion"]):
        answer = clasificacion[index] if index < len(clasificacion) else None
        if _text_equal(answer, item["esperado"]):
            ok_class += 1

    total_arith = max(1, len(bateria["aritmetica"]))
    total_extract = max(1, len(bateria["extraccion"]))
    total_class = max(1, len(bateria["clasificacion"]))
    desglose = {
        "aritmetica": round(ok_arith / total_arith, 4),
        "extraccion": round(ok_extract / total_extract, 4),
        "clasificacion": round(ok_class / total_class, 4),
    }
    score = sum(WEIGHTS[key] * desglose[key] for key in WEIGHTS)
    items_ok = ok_arith + ok_extract + ok_class
    items_total = total_arith + total_extract + total_class
    return {
        "score": round(score, 6),
        "desglose": desglose,
        "items_ok": items_ok,
        "items_total": items_total,
        "error": None,
    }
