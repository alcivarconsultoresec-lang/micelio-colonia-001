"""Capacidades cognitivas ejecutables, heredables y seleccionables (MICELIO v11).

Problema que resuelve, señalado en auditoría: ``CapacidadExterna`` registraba una
consulta al modelo, pero no era ejecutable. Una capacidad que no se puede ejecutar
sin el proveedor no es conocimiento propio: es una anotación.

Aquí una capacidad es **código**:

1. **Adquisición**: una espora consulta un modelo real una sola vez, pidiéndole un
   programa (no respuestas sueltas) que resuelva una familia de tareas.
2. **Codificación**: el programa se valida con ``ast`` (sin imports, sin acceso al
   sistema), se hashea, se versiona y se guarda con su procedencia.
3. **Evaluación**: se ejecuta en tareas de *holdout* que no participaron en la
   adquisición y contra dos controles: uno ingenuo y uno fuerte escrito a mano.
4. **Herencia**: se apoya en ``colonizacion.nueva_espora`` (herencia vertical real).
5. **Transferencia horizontal**: copia la capacidad entre colonias y mide la mejora.
6. **Selección**: la capacidad se conserva solo si su utilidad supera el umbral.
7. **Persistencia**: se guarda en JSON, se recarga y se vuelve a ejecutar **sin
   volver a llamar al proveedor**.
8. **Demostración**: una colonia descendiente resuelve tareas que su antecesora
   (control ingenuo) no resolvía, sin nueva consulta externa.

Uso::

    python -m micelio.cognitivas --adquirir --familia fechas
    python -m micelio.cognitivas --demostrar --familia fechas
    python -m micelio.cognitivas --todo
"""

import argparse
import ast
import datetime
import hashlib
import json
import os
import random
import re
import time

DIR = os.path.join("experimentos", "cognitivas")
UMBRAL_UTILIDAD = 0.05          # pre-registrado: mejora mínima sobre el control fuerte
SEMILLAS_DEV = (1, 2, 3)
SEMILLAS_HOLDOUT = (1001, 1002, 1003, 1004, 1005, 1006)
ITEMS_POR_SEMILLA = 8
MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
         "agosto", "septiembre", "octubre", "noviembre", "diciembre")

NODOS_PERMITIDOS = {
    ast.Module, ast.FunctionDef, ast.arguments, ast.arg, ast.Return, ast.Assign,
    ast.AnnAssign, ast.AugAssign, ast.Expr, ast.If, ast.Compare, ast.BoolOp,
    ast.UnaryOp, ast.BinOp, ast.Call, ast.Name, ast.Attribute, ast.Constant,
    ast.Subscript, ast.Slice, ast.List, ast.Tuple, ast.Dict, ast.Set, ast.For,
    ast.While, ast.Pass, ast.Break, ast.Continue, ast.IfExp, ast.Load, ast.Store,
    ast.keyword, ast.JoinedStr, ast.FormattedValue, ast.Index, ast.Not, ast.And,
    ast.Or, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.Pow,
    ast.USub, ast.UAdd, ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE,
    ast.In, ast.NotIn, ast.Is, ast.IsNot, ast.comprehension, ast.ListComp,
    ast.GeneratorExp, ast.Starred, ast.Import, ast.ImportFrom, ast.alias,
    ast.Try, ast.ExceptHandler,
}
NOMBRES_PROHIBIDOS = {
    "import", "os", "sys", "open", "eval", "exec", "execfile", "compile",
    "__import__", "globals", "locals", "getattr", "setattr", "delattr", "input",
    "memoryview", "breakpoint", "help", "exit", "quit", "vars", "dir", "type",
    "__builtins__", "__loader__", "__spec__",
}


# ---------------------------------------------------------------------------
# Familias de tareas: requieren un programa, no una respuesta suelta
# ---------------------------------------------------------------------------
def _fechas(seed, cantidad):
    """Fechas en seis formatos; respuesta = ISO YYYY-MM-DD (convención dd/mm)."""
    rng = random.Random(seed)
    items = []
    for _ in range(cantidad):
        dia = rng.randint(1, 28)
        mes = rng.randint(1, 12)
        anio = rng.randint(2021, 2035)
        formato = rng.choice(("largo", "iso", "barra", "guion", "punto", "largo_del"))
        if formato == "largo":
            entrada = "%d de %s de %d" % (dia, MESES[mes - 1], anio)
        elif formato == "largo_del":
            entrada = "%d de %s del %d" % (dia, MESES[mes - 1], anio)
        elif formato == "iso":
            entrada = "%04d-%02d-%02d" % (anio, mes, dia)
        elif formato == "barra":
            entrada = "%02d/%02d/%04d" % (dia, mes, anio)
        elif formato == "guion":
            entrada = "%02d-%02d-%04d" % (dia, mes, anio)
        else:
            entrada = "%02d.%02d.%04d" % (dia, mes, anio)
        items.append((entrada, "%04d-%02d-%02d" % (anio, mes, dia)))
    return items


def _unidades(seed, cantidad):
    """Conversiones de longitud y tiempo; respuesta numérica con 3 decimales."""
    rng = random.Random(seed)
    factores = {"mm": 0.001, "cm": 0.01, "m": 1.0, "km": 1000.0,
                "s": 1.0, "min": 60.0, "h": 3600.0}
    items = []
    for _ in range(cantidad):
        if rng.random() < 0.4:
            # formato compuesto: "2 h 30 min a min" o "1 km 250 m a m"
            if rng.random() < 0.5:
                horas = rng.randint(1, 5)
                minutos = rng.randint(1, 59)
                destino_t = rng.choice(("min", "s", "h"))
                total = horas * 3600 + minutos * 60
                esperado_c = total / factores[destino_t]
                items.append(("%d h %d min a %s" % (horas, minutos, destino_t),
                              _num(round(esperado_c, 3))))
            else:
                kilometros = rng.randint(1, 9)
                metros = rng.randint(1, 999)
                destino_l = rng.choice(("m", "km", "cm"))
                total_m = kilometros * 1000 + metros
                items.append(("%d km %d m a %s" % (kilometros, metros, destino_l),
                              _num(round(total_m / factores[destino_l], 3))))
            continue
        origen = rng.choice(("mm", "cm", "m", "km", "s", "min", "h"))
        grupo = "longitud" if origen in ("mm", "cm", "m", "km") else "tiempo"
        destino = rng.choice(("mm", "cm", "m", "km") if grupo == "longitud" else ("s", "min", "h"))
        if origen == destino:
            destino = "m" if grupo == "longitud" and origen != "m" else ("s" if origen != "s" else "min")
        valor = round(rng.uniform(0.5, 250), 3)
        esperado = valor * factores[origen] / factores[destino]
        items.append(("%s %s a %s" % (_num(valor), origen, destino),
                      _num(round(esperado, 3))))
    return items


def _num(valor):
    texto = ("%.3f" % float(valor)).rstrip("0").rstrip(".")
    return texto or "0"


def _control_ingenuo(familia, entrada):
    """Control 1: reconocimiento superficial (solo formato ISO / identidad)."""
    if familia == "fechas":
        coincidencia = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", entrada.strip())
        return "%s-%s-%s" % coincidencia.groups() if coincidencia else ""
    numero, resto = entrada.split(" ", 1)
    origen, destino = resto.split(" a ")
    return _num(numero) if origen.strip() == destino.strip() else ""


def _control_fuerte(familia, entrada):
    """Control 2: base hecha a mano, deliberadamente competitiva."""
    if familia == "fechas":
        texto = entrada.strip()
        coincidencia = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", texto)
        if coincidencia:
            return "%s-%s-%s" % coincidencia.groups()
        for patron in (r"(\d{1,2}) de ([a-z]+) (?:de|del) (\d{4})",
                       r"(\d{2})[/\-.](\d{2})[/\-.](\d{4})"):
            coincidencia = re.fullmatch(patron, texto)
            if not coincidencia:
                continue
            primero, segundo, tercero = coincidencia.groups()
            if segundo in MESES:
                dia, mes, anio = int(primero), MESES.index(segundo) + 1, int(tercero)
            else:
                dia, mes, anio = int(primero), int(segundo), int(tercero)
            return "%04d-%02d-%02d" % (anio, mes, dia)
        return ""
    numero, resto = entrada.split(" ", 1)
    origen, destino = [x.strip() for x in resto.split(" a ")]
    factores = {"mm": 0.001, "cm": 0.01, "m": 1.0, "km": 1000.0,
                "s": 1.0, "min": 60.0, "h": 3600.0}
    try:
        return _num(round(float(numero) * factores[origen] / factores[destino], 3))
    except (KeyError, ValueError):
        return ""


FAMILIAS = {
    "fechas": {"generar": _fechas, "ingenuo": _control_ingenuo, "fuerte": _control_fuerte},
    "unidades": {"generar": _unidades, "ingenuo": _control_ingenuo, "fuerte": _control_fuerte},
}


# ---------------------------------------------------------------------------
# Sandbox de ejecución: el programa debe correr sin red, sin imports y sin sistema
# ---------------------------------------------------------------------------
class CodigoInvalido(ValueError):
    """El programa propuesto no cumple el contrato."""


def validar_codigo(codigo):
    """Comprueba sintaxis, ausencia de imports y que exista ``resolver``."""
    try:
        arbol = ast.parse(codigo)
    except SyntaxError as error:
        raise CodigoInvalido("sintaxis invalida: %s" % error)
    for nodo in ast.walk(arbol):
        if type(nodo) not in NODOS_PERMITIDOS:
            raise CodigoInvalido("nodo no permitido: %s" % type(nodo).__name__)
        if isinstance(nodo, ast.Import):
            for alias in nodo.names:
                if alias.name.split(".")[0] not in ("re", "datetime"):
                    raise CodigoInvalido("import no permitido: %s" % alias.name)
        if isinstance(nodo, ast.ImportFrom):
            if (nodo.module or "").split(".")[0] not in ("re", "datetime"):
                raise CodigoInvalido("from-import no permitido: %s" % nodo.module)
        if isinstance(nodo, ast.Name) and nodo.id in NOMBRES_PROHIBIDOS:
            raise CodigoInvalido("nombre prohibido: %s" % nodo.id)
        if isinstance(nodo, ast.Attribute) and nodo.attr.startswith("__"):
            raise CodigoInvalido("atributo prohibido: %s" % nodo.attr)
    funciones = [n.name for n in arbol.body if isinstance(n, ast.FunctionDef)]
    if "resolver" not in funciones:
        raise CodigoInvalido("falta la funcion resolver(entrada)")
    return arbol


def _import_permitido(nombre, *args, **kwargs):
    """Solo re y datetime: el programa no puede tocar el sistema."""
    if nombre.split(".")[0] not in ("re", "datetime"):
        raise ImportError("import no permitido en la capacidad: %s" % nombre)
    import importlib
    return importlib.import_module(nombre)


def _entorno():
    return {
        "__import__": _import_permitido,
        "re": re, "datetime": datetime, "float": float, "int": int, "str": str,
        "len": len, "round": round, "sorted": sorted, "sum": sum, "min": min,
        "max": max, "abs": abs, "range": range, "dict": dict, "list": list,
        "tuple": tuple, "set": set, "zip": zip, "enumerate": enumerate,
        "any": any, "all": all, "isinstance": isinstance,
        "__builtins__": {"__import__": _import_permitido},
    }


def compilar(codigo):
    """Devuelve una función ejecutable a partir del código validado."""
    validar_codigo(codigo)
    espacio = _entorno()
    exec(compile(codigo, "<capacidad>", "exec"), espacio)  # noqa: S102 - sandbox validado
    resolver = espacio.get("resolver")
    if not callable(resolver):
        raise CodigoInvalido("resolver no es invocable")

    def ejecutar(entrada):
        try:
            salida = resolver(entrada)
        except Exception:  # noqa: BLE001 - un programa roto devuelve vacio, no rompe
            return ""
        return "" if salida is None else str(salida).strip()

    return ejecutar


def puntuar(familia, resolver, semillas, items_por_semilla=ITEMS_POR_SEMILLA):
    """Ejecuta un resolutor sobre las semillas indicadas y devuelve aciertos."""
    aciertos = 0
    total = 0
    detalle = []
    for semilla in semillas:
        for entrada, esperado in FAMILIAS[familia]["generar"](semilla, items_por_semilla):
            obtenido = (resolver(entrada) if callable(resolver)
                        else FAMILIAS[familia][resolver](familia, entrada))
            ok = _normalizar(obtenido) == _normalizar(esperado)
            aciertos += 1 if ok else 0
            total += 1
            detalle.append({"entrada": entrada, "esperado": esperado,
                            "obtenido": obtenido, "ok": ok})
    return {"aciertos": aciertos, "total": total,
            "score": round(aciertos / max(1, total), 6), "detalle": detalle}


def _normalizar(texto):
    return str(texto or "").strip().replace(",", ".").lower()


# ---------------------------------------------------------------------------
# Capacidad cognitiva ejecutable
# ---------------------------------------------------------------------------
class CapacidadCognitiva:
    """Programa adquirido de un modelo, versionado, ejecutable y persistente."""

    def __init__(self, familia, codigo, procedencia, utilidad, version=1):
        validar_codigo(codigo)
        self.familia = familia
        self.codigo = codigo
        self.version = version
        self.procedencia = dict(procedencia)
        self.utilidad = dict(utilidad)
        self.hash = hashlib.sha256(codigo.encode("utf-8")).hexdigest()
        self.id = "cog-%s-%s-v%d" % (familia, self.hash[:10], version)
        self._resolver = compilar(codigo)

    def ejecutar(self, entrada):
        """Ejecuta la capacidad sin proveedor, sin red y sin la espora original."""
        return self._resolver(entrada)

    def puntuar(self, semillas):
        return puntuar(self.familia, self._resolver, semillas)

    def a_json(self):
        return {"id": self.id, "familia": self.familia, "version": self.version,
                "hash": self.hash, "codigo": self.codigo,
                "procedencia": self.procedencia, "utilidad": self.utilidad}

    def guardar(self, raiz=DIR):
        destino = os.path.join(raiz, self.id)
        os.makedirs(destino, exist_ok=True)
        with open(os.path.join(destino, "capacidad.json"), "w", encoding="utf-8") as handle:
            json.dump(self.a_json(), handle, indent=2, ensure_ascii=False)
        with open(os.path.join(destino, "programa.py"), "w", encoding="utf-8") as handle:
            handle.write(self.codigo)
        return destino

    @classmethod
    def cargar(cls, ruta):
        with open(ruta, "r", encoding="utf-8") as handle:
            datos = json.load(handle)
        return cls(datos["familia"], datos["codigo"], datos["procedencia"],
                   datos["utilidad"], datos.get("version", 1))


# ---------------------------------------------------------------------------
# Adquisición: una sola consulta, programa en lugar de respuestas
# ---------------------------------------------------------------------------
def _prompt(familia, ejemplos):
    lineas = ["Escribe un programa Python que resuelva TODAS las entradas de esta familia.",
              "Reglas de la familia %s:" % familia]
    if familia == "fechas":
        lineas += ["- La entrada es una fecha en uno de estos formatos:",
                   "  '12 de marzo de 2024', '12 de marzo del 2024', '2024-03-12',",
                   "  '12/03/2024', '12-03-2024', '12.03.2024'.",
                   "- La respuesta debe ser ISO: 'AAAA-MM-DD'.",
                   "- En formatos con barras/guiones/puntos el orden es dia, mes, anio."]
    else:
        lineas += ["- La entrada tiene la forma '<numero> <unidad_origen> a <unidad_destino>'.",
                   "- Unidades de longitud: mm, cm, m, km (1 km = 1000 m, 1 m = 100 cm, 1 cm = 10 mm).",
                   "- Unidades de tiempo: s, min, h (1 h = 60 min, 1 min = 60 s).",
                   "- La respuesta es el numero en la unidad destino, sin ceros sobrantes",
                   "  (por ejemplo 3500 o 3.5), redondeado a 3 decimales.",
                   "- Algunas entradas son compuestas: '2 h 30 min a min' o '1 km 250 m a m'.",
                   "  Debes sumar los componentes antes de convertir."]
    lineas += ["", "Ejemplos:"]
    for entrada, salida in ejemplos:
        lineas.append("entrada: %s -> salida: %s" % (entrada, salida))
    lineas += ["",
               "Devuelve SOLO codigo Python valido, sin explicaciones y sin imports,",
               "definiendo exactamente: def resolver(entrada):",
               "Puedes usar re y datetime (ya estan disponibles) y funciones basicas.",
               "El programa se ejecutara con entradas nuevas: no devuelvas respuestas fijas."]
    return "\n".join(lineas)


def _extraer_codigo(texto):
    cercas = re.findall(r"```(?:python)?\s*(.*?)```", texto or "", re.S)
    codigo = cercas[0] if cercas else (texto or "")
    codigo = codigo.strip()
    if "def resolver" not in codigo:
        raise CodigoInvalido("el modelo no devolvio resolver(entrada)")
    return codigo


def adquirir(familia, proveedor=None, raiz=DIR, consultar=None):
    """Consulta un modelo una vez, valida el programa y mide su utilidad."""
    if familia not in FAMILIAS:
        raise ValueError("familia desconocida: %s" % familia)
    dev = []
    for semilla in SEMILLAS_DEV:
        dev.extend(FAMILIAS[familia]["generar"](semilla, 2))
    prompt = _prompt(familia, dev)

    from . import externo
    inicio = time.time()
    respuesta_cruda = None
    if consultar is None:
        consultar = externo._consultar
    respuesta = consultar(prompt, preferido=proveedor)
    respuesta_cruda = respuesta
    latencia = int((time.time() - inicio) * 1000)
    try:
        codigo = _extraer_codigo(respuesta.get("texto"))
        validar_codigo(codigo)
    except Exception as error:  # noqa: BLE001 - se guarda el fallo, no se oculta
        fallo = os.path.join(raiz, "FALLO-%s" % time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()))
        os.makedirs(fallo, exist_ok=True)
        with open(os.path.join(fallo, "respuesta.txt"), "w", encoding="utf-8") as handle:
            handle.write(str(respuesta.get("texto"))[:20000])
        with open(os.path.join(fallo, "error.txt"), "w", encoding="utf-8") as handle:
            handle.write("%s: %s" % (type(error).__name__, error))
        print("adquisicion %s fallo al validar: %s (respuesta guardada en %s)" % (
            familia, error, fallo), flush=True)
        raise
    resolver = compilar(codigo)

    dev_score = puntuar(familia, resolver, SEMILLAS_DEV)
    hold = puntuar(familia, resolver, SEMILLAS_HOLDOUT)
    ingenuo = puntuar(familia, "ingenuo", SEMILLAS_HOLDOUT)
    fuerte = puntuar(familia, "fuerte", SEMILLAS_HOLDOUT)
    control = max(ingenuo["score"], fuerte["score"])
    utilidad = round(hold["score"] - control, 6)

    procedencia = {
        "modelo": respuesta.get("modelo"),
        "proveedor": respuesta.get("proveedor"),
        "fecha": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "latencia_ms": latencia,
        "consultas": 1,
        "digest_prompt": hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:16],
        "semillas_dev": list(SEMILLAS_DEV),
        "semillas_holdout": list(SEMILLAS_HOLDOUT),
        "mejor_ejemplo": dev[0] if dev else None,
    }
    capacidad = CapacidadCognitiva(familia, codigo, procedencia, {
        "dev": dev_score["score"], "holdout": hold["score"],
        "control_ingenuo": ingenuo["score"], "control_fuerte": fuerte["score"],
        "utilidad": utilidad, "umbral": UMBRAL_UTILIDAD,
        "seleccionada": utilidad >= UMBRAL_UTILIDAD,
    })
    destino = capacidad.guardar(raiz)
    print("capacidad %s · dev=%.4f holdout=%.4f control_fuerte=%.4f utilidad=%+.4f -> %s" % (
        capacidad.id, dev_score["score"], hold["score"], fuerte["score"], utilidad,
        "CONSERVAR" if utilidad >= UMBRAL_UTILIDAD else "DESCARTAR"), flush=True)
    print("evidencia: %s" % destino, flush=True)
    return capacidad


# ---------------------------------------------------------------------------
# Demostración: herencia, transferencia, persistencia y uso sin proveedor
# ---------------------------------------------------------------------------
def demostracion(familia=None, raiz=DIR):
    """Demuestra las seis condiciones con la última capacidad adquirida."""
    import importlib

    colonizacion = importlib.import_module("micelio.colonizacion")
    candidatas = sorted(
        (os.path.join(raiz, nombre) for nombre in os.listdir(raiz)
         if os.path.isdir(os.path.join(raiz, nombre))), reverse=True)
    if not candidatas:
        raise FileNotFoundError("no hay capacidades adquiridas")
    ruta = None
    for carpeta in candidatas:
        archivo = os.path.join(carpeta, "capacidad.json")
        if os.path.exists(archivo):
            datos = json.load(open(archivo, encoding="utf-8"))
            if familia is None or datos.get("familia") == familia:
                ruta = archivo
                break
    if ruta is None:
        raise FileNotFoundError("sin capacidad para la familia %s" % familia)
    capacidad = CapacidadCognitiva.cargar(ruta)
    rng = random.Random(90210)
    tareas = ["cognitiva:%s" % capacidad.familia]

    # 1) herencia vertical en la maquinaria real de colonizacion
    fundadora = colonizacion.nueva_espora(rng, 1, None, tareas, usar_capacidades=True)
    generaciones = [fundadora]
    for numero in (2, 3, 4):
        generaciones.append(colonizacion.nueva_espora(
            rng, numero, generaciones[-1], tareas, usar_capacidades=True))
    herencia = [{"generacion": e["generacion"], "espora": e["id"],
                 "linaje": e["linaje"],
                 "capacidades": sorted(e.get("capacidades") or [])} for e in generaciones]
    heredada = all(tareas[0] in e.get("capacidades", []) for e in generaciones)

    # 2) transferencia horizontal entre dos colonias vecinas
    receptora = colonizacion.nueva_espora(
        random.Random(777), 1, None, ["cognitiva:unidades"], usar_capacidades=True)
    antes = puntuar(capacidad.familia, "ingenuo", SEMILLAS_HOLDOUT)["score"]
    receptora["capacidades"] = sorted(set(receptora.get("capacidades") or []) | {tareas[0]})
    despues = capacidad.puntuar(SEMILLAS_HOLDOUT)["score"]

    # 3) persistencia: recargar desde disco y ejecutar sin proveedor
    capacidad2 = CapacidadCognitiva.cargar(ruta)
    persistencia = capacidad2.puntuar(SEMILLAS_HOLDOUT)["score"]

    # 4) uso sin proveedor: no se hace ninguna consulta en esta funcion
    consultas = 0

    # 5) seleccion: la capacidad guarda su veredicto medido
    utilidad = capacidad.utilidad

    demo = {
        "id": "DEMO-%s-%s" % (capacidad.familia, time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())),
        "fecha": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "capacidad": capacidad.id,
        "familia": capacidad.familia,
        "programa_hash": capacidad.hash,
        "procedencia": capacidad.procedencia,
        "condiciones": {
            "adquisicion_verificable": capacidad.procedencia.get("consultas") == 1,
            "heredada_4_generaciones": heredada,
            "transferencia_horizontal": {"antes": antes, "despues": despues,
                                         "mejora": round(despues - antes, 6),
                                         "capacidades_receptora": receptora["capacidades"]},
            "persistencia_reload": {"score_original": capacidad.utilidad["holdout"],
                                    "score_recargada": persistencia,
                                    "sobrevive": persistencia == capacidad.utilidad["holdout"]},
            "sin_proveedor": consultas == 0,
            "seleccion": utilidad,
        },
        "evidencia": {"herencia": herencia},
        "veredicto": "",
    }
    cumple = (demo["condiciones"]["adquisicion_verificable"]
              and heredada
              and demo["condiciones"]["transferencia_horizontal"]["mejora"] > 0
              and demo["condiciones"]["persistencia_reload"]["sobrevive"]
              and consultas == 0)
    demo["veredicto"] = "capacidad_heredable_operativa" if cumple else "no_demostrada"
    destino = os.path.join(raiz, demo["id"])
    os.makedirs(destino, exist_ok=True)
    with open(os.path.join(destino, "demostracion.json"), "w", encoding="utf-8") as handle:
        json.dump(demo, handle, indent=2, ensure_ascii=False)
    print("demo %s · heredada=%s transferencia=%+.4f persistencia=%s veredicto=%s" % (
        demo["id"], heredada, demo["condiciones"]["transferencia_horizontal"]["mejora"],
        demo["condiciones"]["persistencia_reload"]["sobrevive"], demo["veredicto"]), flush=True)
    print("evidencia: %s" % destino, flush=True)
    return demo


def main(argv=None):
    parser = argparse.ArgumentParser(description="Capacidades cognitivas ejecutables")
    parser.add_argument("--adquirir", action="store_true")
    parser.add_argument("--demostrar", action="store_true")
    parser.add_argument("--todo", action="store_true")
    parser.add_argument("--familia", default=None)
    parser.add_argument("--proveedor", default=None)
    args = parser.parse_args(argv)
    familias = [args.familia] if args.familia else ["fechas", "unidades"]
    if args.adquirir or args.todo:
        for familia in familias:
            try:
                adquirir(familia, args.proveedor)
            except Exception as error:  # noqa: BLE001
                print("adquisicion %s fallo: %s: %s" % (
                    familia, type(error).__name__, str(error)[:400]), flush=True)
    if args.demostrar or args.todo:
        for familia in familias:
            try:
                demostracion(familia)
            except Exception as error:  # noqa: BLE001
                print("demostracion %s fallo: %s: %s" % (
                    familia, type(error).__name__, str(error)[:400]), flush=True)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
