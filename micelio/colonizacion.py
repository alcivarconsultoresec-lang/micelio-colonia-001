"""Colonización de espacios nuevos (MICELIO v6).

Qué mecanismo implementa, en términos reales:

* **Hábitat** = subconjunto del banco de tareas + un clima (desplazamiento de
  objetivo). Cada hábitat exige un genoma distinto porque los objetivos de las
  tareas están en conflicto: no se puede ser óptimo en todos a la vez.
* **Colonia** = población de esporas con genoma y capacidades, asentada en un
  hábitat. Su aptitud se mide en ese hábitat (desarrollo) y en su versión
  desplazada (holdout), con la misma varita que usa el resto del sistema.
* **Colonización** = cuando una colonia alcanza aptitud suficiente en su hábitat,
  emite una **espora de dispersión** que funda una colonia hija en un hábitat
  adyacente, sembrada con ese genoma. La hija debe sobrevivir varias
  generaciones o se extingue (coste de fundación).
* **Flujo génico** = las colonias vecinas intercambian esporas con una
  probabilidad baja; eso permite que una capacidad útil cruce de un espacio a
  otro sin que el sistema la diseñe.
* **Extinción** = una colonia sin aptitud mínima durante N generaciones
  desaparece y libera su espacio, que puede ser recolonizado después.

Persistencia: el estado completo se guarda en cada generación y se puede
reanudar. No hay dependencia de red ni de proveedores.

Uso::

    python -m micelio.colonizacion --generaciones 20 --colonias 1 --resumen
"""

import argparse
import json
import os
import random
import time

from . import banco, mundo
from .persistence import atomic_write_json, read_json

VERSION = "6.0"
BASE = ".runs/colonizacion"

# Partición del banco en espacios con exigencias distintas (objetivos en conflicto).
HABITATS = {
    "cuenca": ["clasificacion", "ordenamiento", "estimacion", "agrupamiento"],
    "ladera": ["optimizacion", "deteccion_anomalias", "secuenciacion", "presupuesto"],
    "delta": ["bandido", "estabilidad", "planificacion", "cooperacion"],
    "cruce": ["clasificacion", "optimizacion", "bandido", "presupuesto"],
    "profundo": ["agrupamiento", "secuenciacion", "cooperacion", "estimacion"],
}

ADYACENCIA = {
    "cuenca": ["ladera", "cruce"],
    "ladera": ["cuenca", "delta", "cruce"],
    "delta": ["ladera", "profundo"],
    "cruce": ["cuenca", "ladera", "profundo"],
    "profundo": ["delta", "cruce"],
}

HABITAT_COGNITIVO = "cognitivo"

UMBRAL_COLONIZACION = 0.62      # aptitud mínima para emitir dispersión
UMBRAL_SUPERVIVENCIA = 0.45     # por debajo, la colonia pierde vitalidad
GENERACIONES_GRACIA = 4         # generaciones antes de extinguirse
FLUJO_GENICO = 0.15             # probabilidad de migración vecina por generación


# --------------------------------------------------------------------------
# Esporas y colonias
# --------------------------------------------------------------------------
def nueva_espora(rng, generacion=1, padre=None, tareas=None, usar_capacidades=False,
                 permitir_adquisicion=True):
    """Crea una espora. Con ``usar_capacidades`` arranca sabiendo solo 2 tareas.

    La cobertura incompleta es deliberada: al colonizar un espacio nuevo la espora
    no sabe hacer todo lo que el espacio exige, y su descendencia debe adquirirlo.
    """
    if padre is None:
        estrategia = {
            "temperatura": round(rng.uniform(0.1, 1.1), 3),
            "exploracion": round(rng.uniform(0.05, 0.9), 3),
            "tasa_mutacion": round(rng.uniform(0.02, 0.45), 3),
        }
        identificador = "e_%06x" % rng.getrandbits(24)
        linaje = "fundadora"
    else:
        estrategia = dict(padre["genoma"]["estrategia"])
        for clave, delta, bajo, alto in (
            ("temperatura", 0.15, 0.05, 1.2),
            ("exploracion", 0.12, 0.02, 0.95),
            ("tasa_mutacion", 0.06, 0.01, 0.5),
        ):
            if rng.random() < 0.6:
                estrategia[clave] = round(
                    max(bajo, min(alto, estrategia[clave] + rng.uniform(-delta, delta))), 3)
        identificador = "e_%06x" % rng.getrandbits(24)
        linaje = padre["id"]
    espora = {
        "id": identificador,
        "generacion": generacion,
        "linaje": linaje,
        "linaje_id": (padre.get("linaje_id") if padre else None) or identificador,
        "genoma": {"id": "g_%06x" % rng.getrandbits(24), "estrategia": estrategia},
    }
    if padre is not None and padre.get("herramientas"):
        # Herencia vertical de artefactos ejecutables: el descendiente recibe
        # referencias a herramientas verificadas, no copias de código en el genoma.
        espora["herramientas"] = sorted(set(padre.get("herramientas") or []))
    if usar_capacidades and tareas:
        if padre is not None and padre.get("capacidades"):
            # herencia vertical de capacidades
            heredadas = list(padre["capacidades"])
            if permitir_adquisicion and rng.random() < 0.5:
                faltan = [x for x in tareas if x not in heredadas]
                if faltan:
                    heredadas.append(rng.choice(faltan))   # adquisición
            espora["capacidades"] = sorted(set(heredadas))
        elif permitir_adquisicion:
            espora["capacidades"] = sorted(rng.sample(list(tareas), min(2, len(tareas))))
        else:
            # En espacios cognitivos nadie nace sabiendo: solo se hereda.
            espora["capacidades"] = []
    return espora


def _aptitud(espora, tareas, salt, usar_capacidades=False, indice_mundo=None):
    """Aptitud en un espacio.

    Si se recibe el índice del mundo abierto, la puntuación sale de las tareas
    dinámicas (que mutan y se multiplican); si no, del banco estático de 12.
    Con capacidades solo cuenta lo que la espora sabe hacer, sobre el tamaño
    completo del espacio.
    """
    if tareas and all(str(x).startswith("cognitiva:") for x in tareas):
        return _aptitud_cognitiva(espora, tareas, usar_capacidades), {}
    if indice_mundo is not None:
        if usar_capacidades and espora.get("capacidades"):
            cubiertas = [x for x in tareas if x in espora["capacidades"]]
            if not cubiertas:
                return 0.0, {}
            suma = sum(mundo.puntuar(indice_mundo[x], espora["genoma"], salt)
                       for x in cubiertas if x in indice_mundo)
            return round(suma / len(tareas), 6), {}
        return mundo.puntuar_espacio(espora["genoma"], tareas, indice_mundo, salt), {}
    if usar_capacidades and espora.get("capacidades"):
        cubiertas = [x for x in tareas if x in espora["capacidades"]]
        if not cubiertas:
            return 0.0, {}
        resultado = banco.evaluar(espora["genoma"], espora["capacidades"], salt, cubiertas)
        # El denominador es el espacio COMPLETO, no solo lo cubierto: si no, perder
        # capacidades subiría la nota (defecto detectado en el A/B: una colonia con
        # menos capacidades parecía mejor porque se la medía solo en lo que sabía).
        suma = sum(item["score"] for item in resultado["tareas"].values())
        return round(suma / len(tareas), 6), resultado["tareas"]
    resultado = banco.evaluar(espora["genoma"], [], salt, tareas)
    return resultado["score"], resultado["tareas"]


def aptitud_colonia(colonia, salt=banco.SALT_DEV):
    tareas = estado["espacios"][colonia["habitat"]]["tareas"]
    puntuaciones = [_aptitud(espora, tareas, salt)[0] for espora in colonia["esporas"]]
    if not puntuaciones:
        return 0.0
    return round(sum(puntuaciones) / len(puntuaciones), 6)


def colonia_fundadora(rng, habitat, tamano=6):
    colonia = {
        "id": "c_%06x" % rng.getrandbits(24),
        "habitat": habitat,
        "fundada_en": 1,
        "origen": "fundadora",
        "linaje_id": None,
        "esporas": [nueva_espora(rng, 1) for _ in range(tamano)],
        "sin_vitalidad": 0,
        "historia": [],
    }
    colonia["linaje_id"] = colonia["esporas"][0].get("linaje_id") if colonia["esporas"] else None
    return colonia


_CACHE_CAPACIDADES = {}


def _cargar_capacidad(familia, raiz=os.path.join("experimentos", "cognitivas")):
    """Carga la capacidad seleccionada de una familia (programa ejecutable)."""
    if familia in _CACHE_CAPACIDADES:
        return _CACHE_CAPACIDADES[familia]
    objeto = None
    if os.path.isdir(raiz):
        from . import cognitivas
        candidatos = []
        for nombre in os.listdir(raiz):
            archivo = os.path.join(raiz, nombre, "capacidad.json")
            if not os.path.exists(archivo):
                continue
            try:
                with open(archivo, "r", encoding="utf-8") as handle:
                    datos = json.load(handle)
            except (OSError, json.JSONDecodeError):
                continue
            if datos.get("familia") != familia:
                continue
            if not (datos.get("utilidad") or {}).get("seleccionada"):
                continue
            candidatos.append((datos.get("procedencia", {}).get("fecha") or "", archivo))
        if candidatos:
            archivo = sorted(candidatos)[-1][1]
            try:
                objeto = cognitivas.CapacidadCognitiva.cargar(archivo)
            except (cognitivas.CodigoInvalido, OSError, json.JSONDecodeError):
                objeto = None
    _CACHE_CAPACIDADES[familia] = objeto
    return objeto


def _aptitud_cognitiva(espora, tareas, usar_capacidades=False):
    """Aptitud en un espacio cognitivo: ejecuta la capacidad heredada o el ingenuo."""
    from . import cognitivas
    total = 0.0
    for tarea in tareas:
        familia = tarea.split(":", 1)[1] if ":" in tarea else tarea
        capacidad = None
        if usar_capacidades and tarea in (espora.get("capacidades") or []):
            capacidad = _cargar_capacidad(familia)
        if capacidad is not None:
            total += capacidad.puntuar(cognitivas.SEMILLAS_HOLDOUT)["score"]
        else:
            total += cognitivas.puntuar(familia, "ingenuo", cognitivas.SEMILLAS_HOLDOUT)["score"]
    return round(total / max(1, len(tareas)), 6)


def _distancia(a, b):
    """Distancia normalizada entre dos estrategias (0 idénticas, 1 opuestas)."""
    claves = ("temperatura", "exploracion", "tasa_mutacion")
    total = 0.0
    for clave in claves:
        total += abs(float(a.get(clave, 0.5)) - float(b.get(clave, 0.5)))
    return min(1.0, total / 1.5)


def _cobertura(colonia, tareas):
    """Fracción del espacio que el campeón sabe ejecutar.

    Una espora sin campo `capacidades` es legada: fue evaluada sobre el espacio
    completo, así que cuenta como cobertura total. Sin esta regla el ecosistema
    vivo arrastraba una cobertura de 0.02 que no describía nada real.
    """
    if not colonia.get("esporas") or not tareas:
        return 0.0
    mejor = max(colonia["esporas"], key=lambda e: e.get("aptitud", 0.0))
    capacidades = mejor.get("capacidades")
    if not capacidades:
        return 1.0
    return min(1.0, len(set(capacidades) & set(tareas)) / float(len(tareas)))

def _especializacion(estado):
    """Cuánto se diferencian los campeones de cada colonia.

    Si todas las colonias llegan al mismo genoma, no hay especialización: hay un
    óptimo único. Si el territorio crece y las distancias crecen con él, cada
    espacio está seleccionando linajes distintos.
    """
    campeones = []
    for colonia in estado["colonias"]:
        if not colonia["esporas"]:
            continue
        mejor = max(colonia["esporas"], key=lambda e: e.get("aptitud", 0.0))
        campeones.append(mejor["genoma"]["estrategia"])
    distancias = []
    for i, primero in enumerate(campeones):
        for segundo in campeones[i + 1:]:
            distancias.append(_distancia(primero, segundo))
    media = round(sum(distancias) / len(distancias), 4) if distancias else 0.0
    parametros = {}
    for clave in ("temperatura", "exploracion", "tasa_mutacion"):
        valores = [float(c.get(clave, 0.5)) for c in campeones]
        if valores:
            media_p = sum(valores) / len(valores)
            varianza = sum((v - media_p) ** 2 for v in valores) / len(valores)
            parametros[clave] = round(varianza ** 0.5, 4)
    return {
        "distancia_media": media,
        "desviacion_parametros": parametros,
        "linajes": len({c.get("origen") for c in estado["colonias"]}),
        "campeones": len(campeones),
    }

def _nuevo_espacio(rng, estado):
    """Crea un espacio nuevo cuando todos los conocidos están ocupados.

    Es la diferencia entre un mapa fijo y un ecosistema que crece: el conjunto de
    hábitats no está cerrado, se amplía cuando la colonia agota los disponibles.
    """
    existentes = set(estado["espacios"])
    indice = 1
    while "espacio_%02d" % indice in existentes:
        indice += 1
    nombre = "espacio_%02d" % indice
    tareas = sorted(rng.sample([t["id"] for t in estado["mundo"]],
                               min(4, len(estado["mundo"]))))
    ocupados = sorted({c["habitat"] for c in estado["colonias"]} & existentes)
    vecinos = sorted(rng.sample(ocupados, min(2, len(ocupados))))
    return nombre, tareas, vecinos

# --------------------------------------------------------------------------
# Un paso de la ecología
# --------------------------------------------------------------------------
def paso(estado, rng, config):
    generacion = int(estado["generacion"]) + 1
    estado["generacion"] = generacion
    migraciones = []
    extinciones = []
    fundaciones = []
    expansiones = []
    dispersiones_descartadas = 0
    necesidades_ecologicas = 0
    transferencias_ejecutables = []
    necesidades_herramientas = 0
    misiones_herramientas = []
    herramientas_compuestas = 0
    misiones_compuestas = 0
    sincronizadas = []
    registro = []

    indice_mundo = mundo.indice(estado.get("mundo") or [])
    tareas_nuevas_mundo = []
    herramientas_exportadas = []
    puente_ecologico = None
    if config.get("cooperacion_ecologica"):
        from .habitat.ecologia import PuenteEcologico
        puente_ecologico = PuenteEcologico(
            os.path.join(config.get("_base_run", BASE), "habitat"), estado)

    # Reparto de territorio por linaje (para la cuota de colonización).
    cuota = float(config.get("cuota_linaje", 0.0) or 0.0)
    conteo_linajes = {}
    for colonia_actual in estado["colonias"]:
        clave_linaje = colonia_actual.get("linaje_id")
        conteo_linajes[clave_linaje] = conteo_linajes.get(clave_linaje, 0) + 1
    total_colonias = max(1, len(estado["colonias"]))

    def _puede_fundar(colonia_objetivo):
        if cuota <= 0:
            return True
        # Ventana de arranque: con muy pocas colonias, cualquier cuota bloquea la
        # primera expansión y el ecosistema se queda en una sola colonia (defecto
        # detectado al ejecutar: cuota 0.35 -> 1 colonia).
        if total_colonias < 4:
            return True
        clave = colonia_objetivo.get("linaje_id")
        return conteo_linajes.get(clave, 0) / total_colonias < cuota

    # Expansión del universo: si todo está ocupado, aparece un espacio nuevo.
    ocupados = {c["habitat"] for c in estado["colonias"]}
    if (len(ocupados) >= len(estado["espacios"])
            and len(estado["colonias"]) < config["max_colonias"]):
        nombre, tareas_nuevas, vecinos = _nuevo_espacio(rng, estado)
        if config.get("mundo_abierto"):
            creadas = mundo.mutar(estado["mundo"], rng, generacion, 1)
            for creada in creadas:
                tareas_nuevas = sorted(set(tareas_nuevas) | {creada["id"]})
                tareas_nuevas_mundo.append(creada["id"])
        estado["espacios"][nombre] = {"tareas": tareas_nuevas}
        estado["adyacencia"][nombre] = list(vecinos)
        for vecino in vecinos:
            estado["adyacencia"].setdefault(vecino, []).append(nombre)
        expansiones.append({"generacion": generacion, "espacio": nombre, "tareas": tareas_nuevas})

    indice_mundo = mundo.indice(estado.get("mundo") or [])
    perturbaciones = []
    cada = int(config.get("perturbacion_cada", 0) or 0)
    if cada > 0 and generacion % cada == 0 and estado["colonias"]:
        objetivo = rng.choice(sorted({c["habitat"] for c in estado["colonias"]}))
        tareas_actuales = list(estado["espacios"][objetivo]["tareas"])
        cuantas = max(1, int(config.get("perturbacion_tareas", 2)))
        disponibles = [x for x in banco.ids() if x not in tareas_actuales]
        rng.shuffle(disponibles)
        for indice in range(min(cuantas, len(tareas_actuales), len(disponibles))):
            posicion = rng.randrange(len(tareas_actuales))
            tareas_actuales[posicion] = disponibles[indice]
        estado["espacios"][objetivo]["tareas"] = tareas_actuales
        perturbaciones.append({"generacion": generacion, "espacio": objetivo,
                               "tareas_nuevas": tareas_actuales})

    for colonia in list(estado["colonias"]):
        tareas = estado["espacios"][colonia["habitat"]]["tareas"]
        # 1. evaluación en el hábitat propio y en su versión desplazada
        for espora in colonia["esporas"]:
            espora["aptitud"] = _aptitud(espora, tareas, banco.SALT_DEV, config.get("capacidades", False), indice_mundo)[0]
            espora["aptitud_holdout"] = _aptitud(espora, tareas, banco.SALT_HOLDOUT, config.get("capacidades", False), indice_mundo)[0]
        colonia["esporas"].sort(key=lambda e: e["aptitud"], reverse=True)
        mejor = colonia["esporas"][0]
        aptitud = round(sum(e["aptitud"] for e in colonia["esporas"]) / len(colonia["esporas"]), 6)
        aptitud_holdout = round(
            sum(e["aptitud_holdout"] for e in colonia["esporas"]) / len(colonia["esporas"]), 6)
        colonia["aptitud"] = aptitud
        colonia["aptitud_holdout"] = aptitud_holdout

        # 2. selección y reproducción local (las mejores se reproducen)
        supervivientes = colonia["esporas"][: max(2, len(colonia["esporas"]) // 2)]
        nuevas = []
        while len(supervivientes) + len(nuevas) < config["tamano_colonia"]:
            if config.get("seleccion_intra"):
                pesos = [max(0.01, float(e.get("aptitud") or 0.0)) for e in supervivientes]
                padre = rng.choices(supervivientes, weights=pesos, k=1)[0]
            else:
                padre = rng.choice(supervivientes)
            nuevas.append(nueva_espora(
                rng, generacion, padre, tareas, config.get("capacidades", False),
                permitir_adquisicion=not any(str(x).startswith("cognitiva:") for x in tareas)))
        for espora in nuevas:
            # Las nuevas se miden en su propio hábitat antes de competir: sin esto
            # no tienen aptitud y no pueden ordenarse (defecto detectado al ejecutar).
            espora["aptitud"] = _aptitud(espora, tareas, banco.SALT_DEV, config.get("capacidades", False), indice_mundo)[0]
            espora["aptitud_holdout"] = _aptitud(espora, tareas, banco.SALT_HOLDOUT, config.get("capacidades", False), indice_mundo)[0]
        colonia["esporas"] = supervivientes + nuevas
        bonus = float(config.get("diversidad", 0.0))
        if bonus > 0:
            referencia = max(colonia["esporas"], key=lambda e: e["aptitud"])["genoma"]["estrategia"]
            colonia["esporas"].sort(
                key=lambda e: e["aptitud"] + bonus * _distancia(
                    referencia, e["genoma"]["estrategia"]),
                reverse=True)
        else:
            colonia["esporas"].sort(key=lambda e: e["aptitud"], reverse=True)
        colonia["esporas"] = colonia["esporas"][: config["tamano_colonia"]]

        # 3. vitalidad: sin aptitud mínima durante GENERACIONES_GRACIA se extingue
        if aptitud < UMBRAL_SUPERVIVENCIA:
            colonia["sin_vitalidad"] = int(colonia.get("sin_vitalidad", 0)) + 1
        else:
            colonia["sin_vitalidad"] = 0

        # 4. colonización: emite dispersión a un hábitat adyacente libre
        if aptitud_holdout >= UMBRAL_COLONIZACION:
            vecinos = [h for h in estado["adyacencia"][colonia["habitat"]]
                       if not any(c["habitat"] == h for c in estado["colonias"])]
            descartes = 0
            if vecinos and len(estado["colonias"]) < config["max_colonias"]:
                predictiva = bool(config.get("dispersion_predictiva", False))
                umbral = float(config.get("umbral_dispersion", 0.45))
                if predictiva:
                    candidatos = []
                    for vecino in vecinos:
                        tareas_vecino = estado["espacios"][vecino]["tareas"]
                        esperado, _ = _aptitud(mejor, tareas_vecino, banco.SALT_DEV,
                                               config.get("capacidades", False), indice_mundo)
                        candidatos.append((esperado, vecino))
                    candidatos.sort(reverse=True)
                    esperado, destino = candidatos[0]
                    if esperado < umbral:
                        dispersiones_descartadas += 1
                        destino = None
                else:
                    destino = rng.choice(vecinos)
                if destino is None:
                    pass
                else:
                    fundador = mejor
                    if cuota > 0:
                        minoritarias = [
                            espora for espora in colonia["esporas"]
                            if espora.get("linaje_id")
                            and conteo_linajes.get(espora["linaje_id"], 0) / total_colonias < cuota
                        ]
                        if minoritarias:
                            fundador = max(minoritarias, key=lambda e: e.get("aptitud", 0.0))
                    tareas_hija_prev = estado["espacios"][destino]["tareas"]
                    hija = {
                        "id": "c_%06x" % rng.getrandbits(24),
                        "habitat": destino,
                        "fundada_en": generacion,
                        "origen": "dispersión desde %s" % colonia["id"],
                        "linaje_id": fundador.get("linaje_id"),
                        "esporas": [nueva_espora(
                            rng, generacion, fundador, tareas_hija_prev,
                            config.get("capacidades", False),
                            permitir_adquisicion=not any(
                                str(x).startswith("cognitiva:") for x in tareas_hija_prev))
                            for _ in range(4)],
                        "sin_vitalidad": 0,
                        "historia": [],
                    }
                    tareas_hija = estado["espacios"][destino]["tareas"]
                    for espora in hija["esporas"]:
                        espora["aptitud"] = _aptitud(espora, tareas_hija, banco.SALT_DEV, config.get("capacidades", False), indice_mundo)[0]
                        espora["aptitud_holdout"] = _aptitud(espora, tareas_hija, banco.SALT_HOLDOUT, config.get("capacidades", False), indice_mundo)[0]
                    hija["aptitud"] = round(
                        sum(e["aptitud"] for e in hija["esporas"]) / len(hija["esporas"]), 6)
                    hija["aptitud_holdout"] = round(
                        sum(e["aptitud_holdout"] for e in hija["esporas"]) / len(hija["esporas"]), 6)
                    estado["colonias"].append(hija)
                    fundaciones.append({"generacion": generacion, "habitat": destino,
                                        "padre": colonia["id"], "hija": hija["id"],
                                        "aptitud_padre_holdout": aptitud_holdout})

        # 5. flujo génico con una colonia vecina ocupada
        vecinas_ocupadas = [c for c in estado["colonias"]
                            if c["id"] != colonia["id"] and c["habitat"] in estado["adyacencia"][colonia["habitat"]]]
        if vecinas_ocupadas and rng.random() < FLUJO_GENICO:
            donante = rng.choice(vecinas_ocupadas)
            campeon = max(donante["esporas"], key=lambda e: e.get("aptitud") or 0.0)
            migrante = nueva_espora(
                rng, generacion, campeon, tareas,
                config.get("capacidades", False), permitir_adquisicion=False)
            colonia["esporas"].append(migrante)
            migraciones.append({"generacion": generacion, "desde": donante["id"],
                                "hacia": colonia["id"], "espora": migrante["id"]})

        # Herramientas: una capacidad demostrada en una colonia vecina se puede
        # adoptar aquí si aporta cobertura real en este espacio.
        if config.get("herramientas"):
            tareas_propias = estado["espacios"][colonia["habitat"]]["tareas"]
            for vecino_id in estado["adyacencia"][colonia["habitat"]]:
                vecino = next((c for c in estado["colonias"] if c["habitat"] == vecino_id), None)
                if vecino is None or not vecino["esporas"] or not colonia["esporas"]:
                    continue
                capacidades_vecino = {cap for espora in vecino["esporas"]
                                      for cap in (espora.get("capacidades") or [])}
                propias = {cap for espora in colonia["esporas"]
                           for cap in (espora.get("capacidades") or [])}
                faltantes = [cap for cap in capacidades_vecino
                             if cap not in propias and cap in tareas_propias]
                if not faltantes:
                    continue
                espora_receptora = max(colonia["esporas"], key=lambda e: e.get("aptitud", 0.0))
                for cap in sorted(faltantes):
                    tarea = indice_mundo.get(cap)
                    if tarea is None:
                        continue
                    ganancia = mundo.puntuar(tarea, espora_receptora["genoma"],
                                             banco.SALT_DEV) / max(1, len(tareas_propias))
                    if ganancia < float(config.get("umbral_herramienta", 0.10)):
                        continue
                    espora_receptora["capacidades"] = sorted(
                        set(espora_receptora.get("capacidades") or []) | {cap})
                    registro_herramienta = estado.setdefault("herramientas", {}).setdefault(
                        cap, {"exportaciones": 0, "ganancia_media": 0.0, "espacios": []})
                    total = registro_herramienta["exportaciones"]
                    registro_herramienta["ganancia_media"] = round(
                        (registro_herramienta["ganancia_media"] * total + ganancia) / (total + 1), 6)
                    registro_herramienta["exportaciones"] = total + 1
                    if colonia["habitat"] not in registro_herramienta["espacios"]:
                        registro_herramienta["espacios"].append(colonia["habitat"])
                    herramientas_exportadas.append({
                        "generacion": generacion, "capacidad": cap,
                        "desde": vecino["id"], "hacia": colonia["id"], "ganancia": round(ganancia, 6)})

        # Cooperación ecológica conectada al motor evolutivo.
        # Una necesidad nace de la cobertura real del campeón; una oferta solo
        # se acepta si donante y receptora superan el umbral en holdout.
        if puente_ecologico is not None and config.get("capacidades", False):
            campeon = max(colonia["esporas"], key=lambda e: e.get("aptitud", 0.0))
            capacidades_campeon = set(campeon.get("capacidades") or [])
            deficits = [t for t in tareas if t not in capacidades_campeon]
            if deficits:
                necesidades_ecologicas += 1
                puente_ecologico.necesidad(
                    colonia, generacion,
                    [{"capacidad": cap, "motivo": "sin cobertura en el campeón"}
                     for cap in deficits])
            umbral_holdout = float(config.get("umbral_cooperacion", 0.35))
            for vecino_habitat in estado["adyacencia"].get(colonia["habitat"], []):
                donante = next((c for c in estado["colonias"]
                                if c["habitat"] == vecino_habitat
                                and c["id"] != colonia["id"]), None)
                if donante is None or not donante.get("esporas"):
                    continue
                campeon_donante = max(
                    donante["esporas"], key=lambda e: e.get("aptitud", 0.0))
                capacidades_donante = set(campeon_donante.get("capacidades") or [])
                ofrecibles = sorted((capacidades_donante & set(tareas)) - capacidades_campeon)
                for capacidad in ofrecibles:
                    if not puente_ecologico.necesidad_compatible(
                            donante, colonia, capacidad):
                        continue
                    score_donante = _aptitud(
                        campeon_donante, [capacidad], banco.SALT_HOLDOUT,
                        False, indice_mundo)[0]
                    if score_donante < umbral_holdout:
                        continue
                    oferta = puente_ecologico.oferta(
                        donante, colonia, capacidad, generacion, score_donante)
                    score_receptora = _aptitud(
                        campeon, [capacidad], banco.SALT_HOLDOUT,
                        False, indice_mundo)[0]
                    validacion = puente_ecologico.aceptar(
                        oferta, score_receptora, umbral_holdout)
                    if not validacion["aceptada"]:
                        continue
                    # La capacidad se incorpora al repertorio heredable del campeón.
                    campeon["capacidades"] = sorted(
                        set(campeon.get("capacidades") or []) | {capacidad})
                    capacidades_campeon.add(capacidad)
                    score_dev = _aptitud(
                        campeon, [capacidad], banco.SALT_DEV, False, indice_mundo)[0]
                    puente_ecologico.feedback(
                        colonia, capacidad, score_dev, score_receptora, generacion)
                    herramientas_exportadas.append({
                        "generacion": generacion, "capacidad": capacidad,
                        "desde": donante["id"], "hacia": colonia["id"],
                        "ganancia": round(score_dev, 6),
                        "holdout_donante": round(score_donante, 6),
                        "holdout_receptora": round(score_receptora, 6),
                        "validada": True})
            # Recalcular aptitud con el repertorio actualizado para que la
            # adquisición tenga efecto en selección, supervivencia y dispersión.
            if capacidades_campeon:
                colonia["aptitud"] = round(sum(
                    _aptitud(e, tareas, banco.SALT_DEV, True, indice_mundo)[0]
                    for e in colonia["esporas"]) / max(1, len(colonia["esporas"])), 6)
                colonia["aptitud_holdout"] = round(sum(
                    _aptitud(e, tareas, banco.SALT_HOLDOUT, True, indice_mundo)[0]
                    for e in colonia["esporas"]) / max(1, len(colonia["esporas"])), 6)

        colonia["historia"].append({
            "generacion": generacion,
            "aptitud": aptitud,
            "aptitud_holdout": aptitud_holdout,
            "esporas": len(colonia["esporas"]),
        })
        registro.append({"colonia": colonia["id"], "habitat": colonia["habitat"],
                         "aptitud": aptitud, "holdout": aptitud_holdout,
                         "esporas": len(colonia["esporas"])})

    # La capa de herramientas ejecutables se acopla al ciclo ecológico sin
    # convertir sus artefactos en etiquetas de tarea del genoma.
    if puente_ecologico is not None and estado["colonias"]:
        sincronizadas = puente_ecologico.sincronizar_herramientas_ejecutables(
            config.get("herramientas_adquiridas") or [], estado["colonias"], generacion)
        transferencias_ejecutables = [x for x in sincronizadas
                                      if x.get("evento") == "transferida" and x.get("ok")]
        necesidades_herramientas = sum(
            1 for x in sincronizadas if x.get("evento") in
            ("transferida", "no_descubierta", "oferta_rechazada", "transferencia_rechazada"))
        misiones_herramientas = [
            mision for resultado_herramienta in sincronizadas
            for mision in (resultado_herramienta.get("misiones") or [])
        ]
        fichas_herramientas = list((estado.get("herramientas_ejecutables") or {}).values())
        herramientas_compuestas = sum(1 for ficha in fichas_herramientas
                                      if ficha.get("dependencias"))
        misiones_compuestas = sum(
            len(ficha.get("misiones") or []) for ficha in fichas_herramientas
            if ficha.get("dependencias"))

    # 6. extinciones
    for colonia in list(estado["colonias"]):
        if int(colonia.get("sin_vitalidad", 0)) >= GENERACIONES_GRACIA:
            estado["colonias"].remove(colonia)
            extinciones.append({"generacion": generacion, "colonia": colonia["id"],
                                "habitat": colonia["habitat"], "motivo": "sin vitalidad"})

    estado["historia"].append({
        "generacion": generacion,
        "colonias": len(estado["colonias"]),
        "habitats_ocupados": sorted({c["habitat"] for c in estado["colonias"]}),
        "fundaciones": len(fundaciones),
        "expansiones": len(expansiones),
        "extinciones": len(extinciones),
        "migraciones": len(migraciones),
        "especializacion": _especializacion(estado),
        "dispersiones_descartadas": dispersiones_descartadas,
        "perturbaciones": len(perturbaciones),
        "tareas_mundo": len(estado.get("mundo") or []),
        "tareas_nuevas": max(0, len(estado.get("mundo") or []) - 12),
        "herramientas_exportadas": len(herramientas_exportadas),
        "transferencias_ecologicas": sum(1 for h in herramientas_exportadas if h.get("validada")),
        "necesidades_ecologicas": necesidades_ecologicas,
        "transferencias_ejecutables": len(transferencias_ejecutables),
        "necesidades_herramientas": necesidades_herramientas,
        "misiones_herramientas_ejecutadas": len(misiones_herramientas),
        "herramientas_compuestas": herramientas_compuestas,
        "misiones_compuestas_ejecutadas": misiones_compuestas,
        "herramientas_ejecutables": len(estado.get("herramientas_ejecutables") or {}),
        "catalogo_herramientas": len(estado.get("herramientas") or {}),
        "cuota_linaje_max": round(max(conteo_linajes.values()) / total_colonias, 4) if conteo_linajes else 0.0,
        "linajes_territorio": len(conteo_linajes),
        "habitat_perturbado": perturbaciones[0]["espacio"] if perturbaciones else None,
        "linaje_max_espacios": max(
            [sum(1 for c in estado["colonias"] if c.get("linaje_id") == l)
             for l in {c.get("linaje_id") for c in estado["colonias"]}] or [0]),
        "cobertura_capacidades": round(
            sum(_cobertura(c, estado["espacios"][c["habitat"]]["tareas"])
                for c in estado["colonias"]) / max(1, len(estado["colonias"])), 3),
        "aptitud_media": round(
            sum(c.get("aptitud", 0.0) for c in estado["colonias"]) / max(1, len(estado["colonias"])), 6),
    })
    return {"generacion": generacion, "colonias": len(estado["colonias"]),
            "habitats": sorted({c["habitat"] for c in estado["colonias"]}),
            "fundaciones": fundaciones, "extinciones": extinciones, "expansiones": expansiones,
            "migraciones": len(migraciones),
            "transferencias_ecologicas": sum(1 for h in herramientas_exportadas if h.get("validada")),
            "necesidades_ecologicas": necesidades_ecologicas,
            "transferencias_ejecutables": len(transferencias_ejecutables),
            "necesidades_herramientas": necesidades_herramientas,
            "misiones_herramientas_ejecutadas": len(misiones_herramientas),
            "herramientas_compuestas": herramientas_compuestas,
            "misiones_compuestas_ejecutadas": misiones_compuestas,
            "herramientas_ejecutables": len(estado.get("herramientas_ejecutables") or {}),
            "herramientas": sincronizadas,
        "cobertura_capacidades": round(
            sum(len(set(c["esporas"][0].get("capacidades") or []))
                for c in estado["colonias"]) / max(1, len(estado["colonias"])), 2), "registro": registro}


# --------------------------------------------------------------------------
# Ciclo con persistencia y reanudación
# --------------------------------------------------------------------------

CAMPOS_ESPORA = ("id", "generacion", "linaje_id", "genoma", "capacidades",
                 "herramientas", "aptitud")
CAMPOS_COLONIA = ("id", "habitat", "fundada_en", "origen", "linaje_id",
                  "sin_vitalidad", "aptitud", "aptitud_holdout", "historia")
MAX_HISTORIA_ESTADO = 20


def _compactar(estado):
    """Copia el estado sin campos derivados ni historial ilimitado.

    El archivo pasó de ~19 MB a una fracción: eso evita el bloqueo del
    sincronizador de OneDrive al reemplazarlo.
    """
    colonias = []
    for colonia in estado.get("colonias") or []:
        limpia = {clave: colonia.get(clave) for clave in CAMPOS_COLONIA if clave in colonia}
        limpia["historia"] = (colonia.get("historia") or [])[-2:]
        limpia["esporas"] = [
            {clave: espora.get(clave) for clave in CAMPOS_ESPORA if clave in espora}
            for espora in (colonia.get("esporas") or [])
        ]
        colonias.append(limpia)
    compacto = {
        "version": estado.get("version"),
        "creado": estado.get("creado"),
        "actualizado": estado.get("actualizado"),
        "generacion": estado.get("generacion"),
        "colonias": colonias,
        "espacios": estado.get("espacios") or {},
        "adyacencia": estado.get("adyacencia") or {},
        "mundo": estado.get("mundo") or [],
        "historia": (estado.get("historia") or [])[-MAX_HISTORIA_ESTADO:],
        "config": estado.get("config") or {},
        "consultas": estado.get("consultas") or [],
        "consultas_usadas": estado.get("consultas_usadas", 0),
        "mapa_colonias_habitat": estado.get("mapa_colonias_habitat") or {},
        "herramientas_ejecutables": estado.get("herramientas_ejecutables") or {},
    }
    if "cierre" in estado:
        compacto["cierre"] = estado["cierre"]
    for extra in ("capacidad_inyectada", "cognitivo_familia"):
        if extra in estado:
            compacto[extra] = estado[extra]
    return compacto


def _anexar_historial(base, registro):
    """Añade una línea al historial sin reescribir el archivo."""
    try:
        os.makedirs(base, exist_ok=True)
        with open(os.path.join(base, "historial.jsonl"), "a", encoding="utf-8") as fh:
            fh.write(json.dumps(registro, ensure_ascii=False) + "\n")
    except OSError:
        pass

def ejecutar(config, base=BASE):
    os.makedirs(base, exist_ok=True)
    ruta = os.path.join(base, "estado.json")
    rng = random.Random(config["seed"])

    if config.get("reanudar") and os.path.exists(ruta):
        try:
            estado = read_json(ruta, None)
        except OSError:
            respaldo = ruta + ".fallback"
            estado = read_json(respaldo, None) if os.path.exists(respaldo) else None
    else:
        estado = {
            "version": VERSION,
            "creado": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "generacion": 0,
            "colonias": [colonia_fundadora(rng, config["habitat_inicial"],
                                          config["tamano_colonia"])],
            "mundo": mundo.inicial(),
            "espacios": {nombre: {"tareas": list(tareas)} for nombre, tareas in HABITATS.items()},
            "adyacencia": {nombre: list(vecinos) for nombre, vecinos in ADYACENCIA.items()},
            "historia": [],
            "config": {k: v for k, v in config.items() if k not in ("reanudar", "_base_run")},
        }
        if config.get("cognitivo"):
            familia = config.get("cognitivo_familia") or "unidades"
            estado["espacios"][HABITAT_COGNITIVO] = {
                "tareas": ["cognitiva:%s" % familia]}
            estado["adyacencia"][HABITAT_COGNITIVO] = ["cruce"]
            estado["adyacencia"].setdefault("cruce", [])
            if HABITAT_COGNITIVO not in estado["adyacencia"]["cruce"]:
                estado["adyacencia"]["cruce"].append(HABITAT_COGNITIVO)
            estado["colonias"].append(colonia_fundadora(
                rng, HABITAT_COGNITIVO, config["tamano_colonia"]))
            estado["cognitivo_familia"] = familia

    estado.setdefault("mundo", mundo.inicial())
    estado.setdefault("herramientas_ejecutables", {})
    config = dict(config)
    config["_base_run"] = base
    inicio = time.time()
    limite_segundos = float(config.get("max_segundos", 0) or 0)
    try:
        while (estado["generacion"] < config["generaciones"]
               and (limite_segundos <= 0 or time.time() - inicio < limite_segundos)):
            resultado = paso(estado, rng, config)
            familia_cog = estado.get("cognitivo_familia")
            if (config.get("cognitivo") and config.get("capacidad")
                    and not estado.get("capacidad_inyectada")
                    and estado["generacion"] >= int(config.get("inyectar_en", 3))):
                tarea_cog = "cognitiva:%s" % familia_cog
                colonias_cog = [c for c in estado["colonias"]
                                if c["habitat"] == HABITAT_COGNITIVO]
                if colonias_cog:
                    colonia_cog = max(colonias_cog, key=lambda c: c.get("aptitud") or 0)
                    receptora = max(colonia_cog["esporas"],
                                    key=lambda e: e.get("aptitud") or 0)
                    receptora["capacidades"] = sorted(
                        set(receptora.get("capacidades") or []) | {tarea_cog})
                    tareas_cog = estado["espacios"][HABITAT_COGNITIVO]["tareas"]
                    aptitud_cog = _aptitud_cognitiva(receptora, tareas_cog, True)
                    receptora["aptitud"] = aptitud_cog
                    receptora["aptitud_holdout"] = aptitud_cog
                    colonia_cog["aptitud"] = aptitud_cog
                    colonia_cog["aptitud_holdout"] = aptitud_cog
                    colonia_cog["sin_vitalidad"] = 0
                    estado["capacidad_inyectada"] = {
                        "generacion": estado["generacion"],
                        "capacidad": config["capacidad"],
                        "espora": receptora["id"],
                        "colonia": colonia_cog["id"],
                    }
                    print("capacidad %s inyectada en %s (%s)" % (
                        config["capacidad"], receptora["id"], colonia_cog["id"]), flush=True)
            if estado["historia"]:
                colonias_cog = [c for c in estado["colonias"]
                                if c["habitat"] == HABITAT_COGNITIVO]
                estado["historia"][-1]["cognitivo"] = {
                    "colonias": len(colonias_cog),
                    "aptitud": round(max((c.get("aptitud") or 0) for c in colonias_cog), 6)
                    if colonias_cog else 0.0,
                    "esporas_con_capacidad": sum(
                        1 for c in colonias_cog for e in c["esporas"]
                        if any(str(x).startswith("cognitiva:")
                               for x in (e.get("capacidades") or []))),
                    "transferidas": sum(
                        1 for c in estado["colonias"]
                        if c["habitat"] != HABITAT_COGNITIVO
                        for e in c["esporas"]
                        if any(str(x).startswith("cognitiva:")
                               for x in (e.get("capacidades") or []))),
                    "capacidad_inyectada": bool(estado.get("capacidad_inyectada")),
                }
            estado["actualizado"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            atomic_write_json(ruta, _compactar(estado))
            if estado["historia"]:
                _anexar_historial(base, estado["historia"][-1])
            print("gen %2d · colonias %d · espacios %d/%d · fundadas %d · extintas %d · aptitud %.4f" % (
                resultado["generacion"], resultado["colonias"], len(resultado["habitats"]),
                len(estado["espacios"]), len(resultado["fundaciones"]), len(resultado["extinciones"]),
                estado["historia"][-1]["aptitud_media"]), flush=True)
    except KeyboardInterrupt:
        estado["cierre"] = {"motivo": "interrupcion",
                            "cuando": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        atomic_write_json(ruta, estado)
        print("cierre seguro: estado guardado", flush=True)

    habitats = sorted({c["habitat"] for c in estado["colonias"]})
    resumen = {
        "estado_json": ruta,
        "generaciones": estado["generacion"],
        "colonias_vivas": len(estado["colonias"]),
        "habitats_ocupados": habitats,
        "habitats_totales": len(estado["espacios"]),
        "colonias_fundadas": sum(h["fundaciones"] for h in estado["historia"]),
        "extinciones": sum(h["extinciones"] for h in estado["historia"]),
        "expansiones": sum(h.get("expansiones", 0) for h in estado["historia"]),
        "migraciones": sum(h["migraciones"] for h in estado["historia"]),
        "transferencias_ecologicas": sum(h.get("transferencias_ecologicas", 0) for h in estado["historia"]),
        "necesidades_ecologicas": sum(h.get("necesidades_ecologicas", 0) for h in estado["historia"]),
        "transferencias_ejecutables": sum(h.get("transferencias_ejecutables", 0) for h in estado["historia"]),
        "necesidades_herramientas": sum(h.get("necesidades_herramientas", 0) for h in estado["historia"]),
        "misiones_herramientas_ejecutadas": sum(h.get("misiones_herramientas_ejecutadas", 0) for h in estado["historia"]),
        "herramientas_compuestas": sum(1 for ficha in (estado.get("herramientas_ejecutables") or {}).values() if ficha.get("dependencias")),
        "misiones_compuestas_ejecutadas": sum(h.get("misiones_compuestas_ejecutadas", 0) for h in estado["historia"]),
        "herramientas_ejecutables": len(estado.get("herramientas_ejecutables") or {}),
        "aptitud_media_final": estado["historia"][-1]["aptitud_media"] if estado["historia"] else None,
        "duracion_s": round(time.time() - inicio, 2),
        "serie": [{"gen": h["generacion"], "colonias": h["colonias"],
                   "habitats": len(h["habitats_ocupados"]),
                   "espacios": len(estado["espacios"])} for h in estado["historia"]],
    }
    atomic_write_json(os.path.join(base, "resumen.json"), resumen)
    return resumen


def main(argv=None):
    parser = argparse.ArgumentParser(description="Colonización de espacios (MICELIO v6)")
    parser.add_argument("--generaciones", type=int, default=20)
    parser.add_argument("--tamano-colonia", type=int, default=8)
    parser.add_argument("--max-colonias", type=int, default=6)
    parser.add_argument("--habitat-inicial", default="cuenca")
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--reanudar", action="store_true")
    parser.add_argument("--dispersion-predictiva", action="store_true",
                        help="solo funda colonias si el candidato supera el umbral (refutado: frena la expansion)")
    parser.add_argument("--umbral-dispersion", type=float, default=0.45)
    parser.add_argument("--max-segundos", type=float, default=0,
                        help="presupuesto de tiempo de pared (0 = sin limite)")
    parser.add_argument("--novedad-cada", type=int, default=0,
                        help="cada N generaciones nace una tarea nueva (mundo abierto)")
    parser.add_argument("--seleccion-intra", action="store_true",
                        help="la descendencia favorece a las esporas con mayor aptitud")
    parser.add_argument("--cognitivo", action="store_true",
                        help="añade un habitat cognitivo con tareas de capacidad")
    parser.add_argument("--cognitivo-familia", default="unidades")
    parser.add_argument("--capacidad", default=None,
                        help="id de capacidad a inyectar en el habitat cognitivo")
    parser.add_argument("--inyectar-en", type=int, default=3)
    parser.add_argument("--herramientas", action="store_true",
                        help="permite exportar capacidades entre colonias vecinas")
    parser.add_argument("--herramienta-adquirida", action="append", default=[],
                        help="ruta a manifiesto JSON de una herramienta adquirida y validada; puede repetirse")
    parser.add_argument("--cooperacion-ecologica", action="store_true",
                        help="conecta necesidades, ofertas, holdout y feedback al hábitat persistente")
    parser.add_argument("--umbral-cooperacion", type=float, default=0.35,
                        help="aptitud holdout mínima para aceptar una capacidad vecina")
    parser.add_argument("--umbral-herramienta", type=float, default=0.10)
    parser.add_argument("--cuota-linaje", type=float, default=0.0,
                        help="fraccion maxima de territorio por linaje antes de bloquear su expansion (0 = sin cuota)")
    parser.add_argument("--mundo-abierto", action="store_true",
                        help="las tareas mutan y se multiplican: entorno abierto")
    parser.add_argument("--perturbacion-cada", type=int, default=0,
                        help="cada N generaciones un espacio cambia de condiciones (0 = nunca)")
    parser.add_argument("--perturbacion-tareas", type=int, default=2,
                        help="cuantas tareas del espacio se sustituyen")
    parser.add_argument("--diversidad", type=float, default=0.6,
                        help="bonus por distancia al campeon local")
    parser.add_argument("--capacidades", action="store_true",
                        help="las esporas deben adquirir capacidades para cada espacio")
    parser.add_argument("--base", default=BASE)
    args = parser.parse_args(argv)
    config = {
        "generaciones": args.generaciones,
        "tamano_colonia": args.tamano_colonia,
        "max_colonias": args.max_colonias,
        "habitat_inicial": args.habitat_inicial,
        "seed": args.seed,
        "reanudar": args.reanudar,
        "capacidades": args.capacidades,
        "diversidad": args.diversidad,
        "mundo_abierto": args.mundo_abierto,
        "herramientas": args.herramientas,
        "herramientas_adquiridas": args.herramienta_adquirida,
        "cooperacion_ecologica": args.cooperacion_ecologica,
        "umbral_cooperacion": args.umbral_cooperacion,
        "seleccion_intra": args.seleccion_intra,
        "cognitivo": args.cognitivo,
        "cognitivo_familia": args.cognitivo_familia,
        "capacidad": args.capacidad,
        "inyectar_en": args.inyectar_en,
        "umbral_herramienta": args.umbral_herramienta,
        "cuota_linaje": args.cuota_linaje,
        "novedad_cada": args.novedad_cada,
        "max_segundos": args.max_segundos,
        "perturbacion_cada": args.perturbacion_cada,
        "perturbacion_tareas": args.perturbacion_tareas,
        "dispersion_predictiva": args.dispersion_predictiva,
        "umbral_dispersion": args.umbral_dispersion,
    }
    resumen = ejecutar(config, base=args.base)
    print(json.dumps(resumen, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
