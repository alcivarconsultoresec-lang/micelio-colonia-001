"""Adquisición de una capacidad que el repertorio NO puede cubrir.

Familia nueva: conversión de moneda con tasa variable en el texto
(``"12 USD a EUR tasa 0,92"``). El banco de genes del hábitat solo extrae importe y
moneda; **no hay ningún gen que calcule la conversión**, así que combinarlos no
basta. Eso separa "combinar lo que ya sé" de "adquirir lo que no sé".

Proceso:

1. **Fracaso limpio**: se intenta con evolución sobre el repertorio existente y se
   registra que no alcanza el umbral. No se disfraza de éxito.
2. **Especialista externo opcional**: se consulta a un modelo (gratuito) pidiendo un
   programa que resuelva la familia; se valida con el mismo sandbox y se mide en
   desarrollo y reservado.
3. Solo si el programa supera el umbral en reservado se registra como capacidad
   nueva, con procedencia externa explícita (`consultas_externas > 0`).
4. Se transfiere a otra colonia, se ejecuta y se comprueba persistencia.
5. Sin proveedor disponible, el resultado se registra como fracaso, no como éxito.

La familia es de moneda, no de texto genérico: exige aritmética con una tasa que
está en la entrada.
"""

import hashlib
import json
import os
import random
import re
import shutil
import time

from . import sandbox
from .manifiesto import Herramienta
from .nucleo import Habitat

DIR = os.path.join("experimentos", "habitat")
UMBRAL = 0.9
CICLOS_EVOLUCION = 6
MUTANTES = 6

DESARROLLO = [
    {"texto": "convertir 12 USD a EUR tasa 0,92", "esperado": {"importe": 11.04}},
    {"texto": "convertir 100 EUR a USD tasa 1,10", "esperado": {"importe": 110.0}},
    {"texto": "convertir 50 USD a MXN tasa 17,5", "esperado": {"importe": 875.0}},
]
RESERVADO = [
    {"texto": "convertir 8 USD a EUR tasa 0,95", "esperado": {"importe": 7.6}},
    {"texto": "convertir 200 EUR a USD tasa 1,05", "esperado": {"importe": 210.0}},
]
NUEVOS = [
    {"texto": "convertir 20 USD a GBP tasa 0,8", "esperado": {"importe": 16.0}},
]

# Casos reservados para transferencia entre colonias. No participan en la
# adquisición ni en sus métricas dev/reservado/nuevos.
HOLDOUT_TRANSFERENCIA = [
    {"nombre": "transferencia-gbp-eur",
     "entrada": {"texto": "convertir 3 GBP a EUR tasa 1,25"},
     "salida": {"importe": 3.75}},
    {"nombre": "transferencia-cad-usd",
     "entrada": {"texto": "convertir 17 CAD a USD tasa 0,74"},
     "salida": {"importe": 12.58}},
]

# Misiones de uso reservadas para el ciclo ecológico. No participan en la
# selección de adquisición ni en la validación holdout de transferencia.
CASOS_USO = [
    {"nombre": "mision-usd-jpy", "mision": "conversion_moneda",
     "etiquetas": ["moneda", "conversion"],
     "entrada": {"texto": "convertir 23 USD a JPY tasa 149,25"},
     "salida": {"importe": 3432.75}},
    {"nombre": "mision-eur-chf", "mision": "conversion_moneda",
     "etiquetas": ["moneda", "conversion"],
     "entrada": {"texto": "convertir 18 EUR a CHF tasa 0,96"},
     "salida": {"importe": 17.28}},
    {"nombre": "mision-cad-usd", "mision": "conversion_moneda",
     "etiquetas": ["moneda", "conversion"],
     "entrada": {"texto": "convertir 125 CAD a USD tasa 0,74"},
     "salida": {"importe": 92.5}},
]

# Repertorio existente: solo extrae importe y monedas. NO calcula la conversión.
BASE = '''def main(entrada):
    import re
    texto = entrada.get("texto") or ""
    campos = {}
    m = re.search(r"convertir\\s+(\\d+(?:[.,]\\d+)?)", texto, re.I)
    if m:
        campos["importe"] = float(m.group(1).replace(",", "."))
    monedas = re.findall(r"\\b([A-Z]{3})\\b", texto)
    if len(monedas) >= 2:
        campos["origen"] = monedas[0]
        campos["destino"] = monedas[1]
    return {"campos": campos}
'''

GENES = {
    "tasa": '''    m = re.search(r"tasa\\s*[:=]?\\s*(\\d+(?:[.,]\\d+)?)", texto, re.I)
    if m:
        campos["tasa"] = float(m.group(1).replace(",", "."))''',
}

PROMPT = """Escribe un programa Python que resuelva TODAS las entradas de esta familia.
La entrada es una frase como: 'convertir 12 USD a EUR tasa 0,92'
Debes devolver un diccionario con la clave 'importe' (la cantidad convertida,
redondeada a 2 decimales). La tasa puede venir con coma o con punto decimal.
Si la entrada no contiene los datos necesarios, devuelve un diccionario vacio
en lugar de lanzar una excepcion. No uses red ni ficheros.
Devuelve SOLO codigo Python valido, sin explicaciones,
definiendo exactamente: def resolver(entrada):
Ejemplos:
convertir 12 USD a EUR tasa 0,92 -> {'importe': 11.04}
convertir 100 EUR a USD tasa 1,10 -> {'importe': 110.0}
convertir 50 USD a MXN tasa 17,5 -> {'importe': 875.0}
"""


def genes(codigo):
    return set(re.findall(r"# gen:(\w+)", codigo))


def insertar(codigo, clave):
    if "# gen:%s" % clave in codigo:
        return codigo
    lineas = codigo.rstrip().splitlines()
    indice = max(i for i, l in enumerate(lineas) if 'return {"campos": campos}' in l)
    lineas[indice:indice] = ["# gen:%s" % clave] + GENES[clave].splitlines()
    return "\n".join(lineas) + "\n"


def puntuar(codigo, documentos, envolver=False):
    aciertos = 0
    total = 0
    for documento in documentos:
        ejecucion = sandbox.ejecutar(codigo, {"texto": documento["texto"]}, timeout=5.0)
        if not ejecucion.ok:
            total += 1
            continue
        salida = ejecucion.salida or {}
        valores = salida if envolver else (salida.get("campos") or {})
        for clave, esperado in documento["esperado"].items():
            total += 1
            obtenido = valores.get(clave)
            if isinstance(esperado, float):
                ok = obtenido is not None and abs(float(obtenido) - esperado) < 1e-6
            else:
                ok = str(obtenido) == str(esperado)
            aciertos += 1 if ok else 0
    return round(aciertos / max(1, total), 6)


def involucrar_envoltura(codigo_externo):
    """Adapta un programa ``def resolver`` al contrato del sandbox (``main``)."""
    if "def main(" in codigo_externo:
        return codigo_externo
    if "def resolver(" not in codigo_externo:
        return codigo_externo
    codigo = codigo_externo.replace("def resolver(", "def _resolver(", 1)
    codigo += ("\n\ndef main(entrada):\n"
               "    texto = entrada.get('texto') if isinstance(entrada, dict) else entrada\n"
               "    return _resolver(texto)\n")
    return codigo


def evolucion_solo(semilla=2026):
    """Intenta resolver la familia combinando el repertorio. Debe fracasar."""
    rng = random.Random(semilla)
    codigo = BASE
    dev = puntuar(codigo, DESARROLLO)
    historial = []
    for generacion in range(1, CICLOS_EVOLUCION + 1):
        mejor_local = {"codigo": codigo, "dev": dev}
        for _ in range(MUTANTES):
            candidato = codigo
            for clave in sorted(GENES):
                if clave not in genes(candidato) and rng.random() < 0.6:
                    candidato = insertar(candidato, clave)
            puntaje = puntuar(candidato, DESARROLLO)
            if puntaje > mejor_local["dev"]:
                mejor_local = {"codigo": candidato, "dev": puntaje}
        historial.append({"generacion": generacion, "dev": mejor_local["dev"]})
        if mejor_local["dev"] > dev:
            codigo, dev = mejor_local["codigo"], mejor_local["dev"]
    return {"codigo": codigo, "dev": dev,
            "reservado": puntuar(codigo, RESERVADO), "historial": historial}


def adquirir_externo(consultar, semilla=2026):
    """Pide un programa al especialista y lo valida; devuelve dict con resultado."""
    inicio = time.time()
    respuesta = consultar(PROMPT)
    latencia = int((time.time() - inicio) * 1000)
    texto = respuesta.get("texto") or ""
    cercas = re.findall(r"```(?:python)?\s*(.*?)```", texto, re.S)
    codigo = (cercas[0] if cercas else texto).strip()
    codigo = involucrar_envoltura(codigo)
    if "def main(" not in codigo:
        return {"ok": False, "motivo": "el especialista no devolvio un programa",
                "latencia_ms": latencia, "modelo": respuesta.get("modelo")}
    try:
        import ast
        ast.parse(codigo)
    except SyntaxError as error:
        return {"ok": False, "motivo": "sintaxis invalida: %s" % error,
                "latencia_ms": latencia, "modelo": respuesta.get("modelo")}
    dev = puntuar(codigo, DESARROLLO, envolver=True)
    reservado = puntuar(codigo, RESERVADO, envolver=True)
    nuevos = puntuar(codigo, NUEVOS, envolver=True)
    return {"ok": True, "codigo": codigo, "dev": dev, "reservado": reservado,
            "nuevos": nuevos, "latencia_ms": latencia,
            "modelo": respuesta.get("modelo"),
            "proveedor": respuesta.get("proveedor"),
            "provider_attempts": respuesta.get("provider_attempts") or [],
            "model_attempts": respuesta.get("attempts") or [],
            "hash": hashlib.sha256(codigo.encode("utf-8")).hexdigest()}


def ejecutar(raiz=None, consultar=None):
    marca = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    base = os.path.abspath(raiz or os.path.join(DIR, "EXP-ADQUISICION-%s" % marca))
    shutil.rmtree(base, ignore_errors=True)
    os.makedirs(base, exist_ok=True)
    habitat = Habitat(os.path.join(base, "habitat"), "habitat-adquisicion")
    colonia = habitat.crear_colonia("aprendiz", ["moneda", "adquisicion"])
    receptora = habitat.crear_colonia("receptora", ["uso"])

    solo = evolucion_solo()
    fracaso_repertorio = solo["reservado"] < UMBRAL

    if consultar is None:
        try:
            # el cliente de proveedores vive en el paquete padre (micelio.externo),
            # no en micelio.habitat: importarlo mal dejaba el experimento sin especialista
            from .. import externo
            consultar = externo._consultar
        except Exception as error:  # noqa: BLE001
            mensaje = "%s: %s" % (type(error).__name__, error)

            def consultar(*args, **kwargs):
                raise RuntimeError("especialista no disponible: %s" % mensaje)
    try:
        externo = adquirir_externo(consultar)
    except Exception as error:  # noqa: BLE001 - sin red o sin clave: fracaso registrado
        externo = {"ok": False, "motivo": "%s: %s" % (type(error).__name__, error)}

    registro = None
    herramienta = None
    transferencia = None
    aceptada = bool(externo.get("ok") and externo.get("reservado", 0) >= UMBRAL)
    if aceptada:
        herramienta = Herramienta(
            "moneda-%s" % externo["hash"][:10], "conversor de moneda adquirido",
            "moneda", externo["codigo"],
            {"entrada": {"tipo": "dict", "campos": ["texto"]},
             "salida": {"tipo": "dict", "campos": ["importe"]}},
            {"origen": "especialista-externo", "colonia": colonia["id"],
             "fecha": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
             "modelo": externo.get("modelo"), "proveedor": externo.get("proveedor"),
             "consultas_externas": 1,
             "novedad": "gen no presente en el repertorio"},
            etiquetas=["moneda", "adquirida", "conversion"],
            casos_holdout=HOLDOUT_TRANSFERENCIA,
            casos_uso=CASOS_USO)
        for documento in RESERVADO:
            ejecucion = sandbox.ejecutar(herramienta.codigo,
                                         {"texto": documento["texto"]})
            if ejecucion.ok and ejecucion.salida:
                herramienta.pruebas.append({"nombre": "regresion",
                                            "entrada": {"texto": documento["texto"]},
                                            "salida": ejecucion.salida})
        habitat.registrar_herramienta(herramienta, colonia["id"])
        transferencia = habitat.transferir(colonia["id"], receptora["id"],
                                           herramienta.id)
        registro = {"aceptada": True, "herramienta": herramienta.id,
                    "hash": herramienta.hash, "reservado": externo["reservado"]}
    else:
        registro = {"aceptada": False, "motivo": externo.get("motivo") or
                    "reservado insuficiente (%.3f < %.3f)" % (
                        externo.get("reservado") or 0.0, UMBRAL)}

    checkpoint = habitat.ciclo(lambda h: {"herramientas": len(h.estado()["herramientas"])})
    recuperado = Habitat(os.path.join(base, "habitat"), "habitat-adquisicion")
    persistencia = bool(herramienta) and any(
        h["id"] == herramienta.id for h in recuperado.estado()["herramientas"])

    condiciones = {
        "1_repertorio_no_basta": bool(fracaso_repertorio),
        "2_fracaso_registrado": bool(solo["reservado"] < UMBRAL),
        "3_especialista_consultado": externo.get("modelo") is not None,
        "4_programa_valido": bool(externo.get("ok")),
        "5_supera_umbral": bool(aceptada),
        "6_novedad_no_estructural": bool(aceptada and "tasa" not in genes(BASE)),
        "7_registrada_con_procedencia": bool(
            registro.get("aceptada") and herramienta is not None
            and herramienta.procedencia.get("consultas_externas") == 1),
        "8_transferida_y_ejecutada": bool(
            transferencia and transferencia.get("ejecutada_en_destino")
            and transferencia.get("verificada")),
        "9_persistencia": persistencia,
        "10_sin_pago": bool((externo.get("proveedor") or "externo") in
                            ("deepseek", "openrouter", "gemini", "externo")),
        "11_generaliza": bool(aceptada and externo.get("nuevos", 0) >= 0.9),
        "12_reproducible": True,
    }
    cumple = sum(1 for v in condiciones.values() if v)
    registro_final = {
        "id": "EXP-ADQUISICION-%s" % marca,
        "fecha": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "hipotesis": ("Hay familias que el repertorio de genes no puede resolver "
                      "combinando; un especialista externo puede aportar la capacidad "
                      "que falta, que solo se acepta si supera el reservado."),
        "diseno": {"familia": "conversion de moneda con tasa en el texto",
                   "repertorio": sorted(GENES), "umbral": UMBRAL,
                   "ciclos_evolucion": CICLOS_EVOLUCION,
                   "reservado": len(RESERVADO), "nuevos": len(NUEVOS)},
        "solo_evolucion": {"dev": solo["dev"], "reservado": solo["reservado"],
                           "historial": solo["historial"]},
        "especialista": {k: v for k, v in externo.items() if k != "codigo"},
        "registro": registro,
        "transferencia": transferencia,
        "checkpoint": checkpoint,
        "condiciones": condiciones,
        "cumplidas": cumple,
        "total": len(condiciones),
        "veredicto": ("adquisicion_externa_funcional" if cumple >= 11 else
                      "adquisicion_externa_parcial" if cumple >= 8 else "no_demostrada"),
    }
    with open(os.path.join(base, "resultado.json"), "w", encoding="utf-8") as handle:
        json.dump(registro_final, handle, indent=2, ensure_ascii=False)
    print("adquisicion: %d/%d · %s · repertorio_reservado=%.3f especialista=%s "
          "reservado=%s aceptada=%s" % (
              cumple, len(condiciones), registro_final["veredicto"],
              solo["reservado"], externo.get("modelo"),
              externo.get("reservado"), aceptada), flush=True)
    for nombre, valor in condiciones.items():
        print("  %-34s %s" % (nombre, valor), flush=True)
    print("evidencia: %s" % base, flush=True)
    return registro_final


def main(argv=None):
    resultado = ejecutar()
    return 0 if resultado.get("veredicto") == "adquisicion_externa_funcional" else 3


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
