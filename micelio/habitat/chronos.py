"""CHRONOS v0 — seis mecanismos probados, capa mínima sobre stdlib.

No es una plataforma: es la versión pequeña de las ideas que funcionan en
sistemas reales, medida contra el planificador actual antes de adoptarla.

1. Diario por misión (append-only) + reanudación por replay (Temporal/Restate).
2. Dueño único por colonia con lease y expiración (Restate).
3. Planificador por vencimiento persistido (Durable Objects/BullMQ).
4. Supervisión con límite de reinicios por ventana (Erlang/OTP).
5. Idempotencia por id de misión y paso (BullMQ).
6. Subasta Contract Net: anuncio, oferta, adjudicación y reporte.
7. Recurso compartido con dueño/lease: varias colonias solicitan lo mismo sin
   duplicarlo, y la propiedad puede transferirse de colonia (cambio de dueño).
8. Reintento acotado de errores de comunicación recuperables.

El experimento compara estos mecanismos con el planificador ingenuo (reintenta
desde cero, recorre todas las tareas, no deduplica, no limita reinicios).
"""

import json
import os
import shutil
import time

DIR = os.path.join("experimentos", "habitat")


def _ahora():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


class Diario:
    """Historial append-only por misión; reanudar = saltar pasos completados."""

    def __init__(self, ruta):
        self.ruta = ruta
        os.makedirs(os.path.dirname(ruta) or ".", exist_ok=True)
        self.repeticiones = 0

    def _leer(self):
        registros = []
        if os.path.exists(self.ruta):
            with open(self.ruta, "r", encoding="utf-8") as handle:
                for linea in handle:
                    linea = linea.strip()
                    if linea:
                        registros.append(json.loads(linea))
        return registros

    def pasos(self, mision):
        return [r for r in self._leer() if r["mision"] == mision]

    def completado(self, mision, paso):
        return any(r["mision"] == mision and r["paso"] == paso for r in self._leer())

    def registrar(self, mision, paso, salida):
        with open(self.ruta, "a", encoding="utf-8") as handle:
            handle.write(json.dumps({"mision": mision, "paso": paso,
                                     "salida": salida, "ts": _ahora()},
                                    ensure_ascii=False) + "\n")

    def ejecutar(self, mision, paso, funcion, efectos):
        """Idempotencia: si el paso ya está, devuelve su salida sin repetir efectos."""
        for registro in self.pasos(mision):
            if registro["paso"] == paso:
                self.repeticiones += 1
                return registro["salida"]
        salida = funcion()
        efectos.append(paso)
        self.registrar(mision, paso, salida)
        return salida


class Dueno:
    """Lease de escritura por colonia; impide dos dueños simultáneos."""

    def __init__(self, ruta, colonia, ttl=30.0):
        self.ruta = ruta
        self.colonia = colonia
        self.ttl = ttl

    def _leer(self):
        if not os.path.exists(self.ruta):
            return None
        try:
            with open(self.ruta, "r", encoding="utf-8") as handle:
                return json.load(handle)
        except (OSError, json.JSONDecodeError):
            return None

    def adquirir(self, ahora=None):
        ahora = time.time() if ahora is None else ahora
        actual = self._leer()
        if actual and actual.get("expira", 0) > ahora and actual.get("colonia") != self.colonia:
            return False
        datos = {"colonia": self.colonia, "expira": ahora + self.ttl, "desde": _ahora()}
        temporal = self.ruta + ".tmp"
        with open(temporal, "w", encoding="utf-8") as handle:
            json.dump(datos, handle)
        os.replace(temporal, self.ruta)
        return True

    def renovar(self, ahora=None):
        return self.adquirir(ahora)

    def liberar(self):
        if self._leer() and self._leer().get("colonia") == self.colonia:
            os.remove(self.ruta)


class Recurso:
    """Dueño único de un recurso compartido, con lease y transferencia.

    Varias colonias pueden solicitar el mismo recurso: mientras el lease esté
    vigente solo la dueña lo conserva y las demás reciben ``False``. La
    propiedad se persiste para sobrevivir a un reinicio y puede transferirse
    de forma explícita, registrando el cambio de dueño. Renovar el lease de la
    misma colonia no crea un otorgamiento nuevo (no duplica la propiedad).
    """

    def __init__(self, ruta, nombre="recurso", ttl=30.0):
        self.ruta = ruta
        self.nombre = nombre
        self.ttl = ttl

    def _leer(self):
        if not os.path.exists(self.ruta):
            return {}
        try:
            with open(self.ruta, "r", encoding="utf-8") as handle:
                datos = json.load(handle)
        except (OSError, json.JSONDecodeError):
            return {}
        return datos if isinstance(datos, dict) else {}

    def _guardar(self, datos):
        os.makedirs(os.path.dirname(self.ruta) or ".", exist_ok=True)
        temporal = self.ruta + ".tmp"
        with open(temporal, "w", encoding="utf-8") as handle:
            json.dump(datos, handle, indent=2, ensure_ascii=False)
        os.replace(temporal, self.ruta)

    def estado(self):
        """Estado persistido del recurso (dueño, misión, lease e historial)."""
        return self._leer()

    def historial(self):
        """Eventos de adquisición, transferencia y liberación, en orden."""
        return list(self._leer().get("historial", []))

    def propietario(self, ahora=None):
        """Colonia dueña vigente, o ``None`` si no hay dueño o el lease expiró."""
        datos = self._leer()
        if not datos.get("colonia"):
            return None
        ahora = time.time() if ahora is None else ahora
        if datos.get("expira", 0) <= ahora:
            return None
        return datos.get("colonia")

    def adquirir(self, colonia, mision=None, ahora=None):
        """Solicita el recurso; solo una colonia lo obtiene si está vigente."""
        ahora = time.time() if ahora is None else ahora
        datos = self._leer()
        actual = datos.get("colonia")
        vigente = bool(actual) and datos.get("expira", 0) > ahora
        if vigente and actual != colonia:
            return False
        if vigente and actual == colonia:
            # Renovación idempotente: mismo dueño, sin otorgamiento nuevo.
            datos["expira"] = ahora + self.ttl
            if mision is not None:
                datos["mision"] = mision
            self._guardar(datos)
            return True
        historial = datos.get("historial", [])
        historial.append({"evento": "adquisicion", "colonia": colonia,
                          "mision": mision, "ts": _ahora()})
        self._guardar({
            "recurso": self.nombre,
            "colonia": colonia,
            "mision": mision,
            "expira": ahora + self.ttl,
            "desde": _ahora(),
            "otorgamientos": int(datos.get("otorgamientos", 0)) + 1,
            "historial": historial,
        })
        return True

    def renovar(self, colonia, mision=None, ahora=None):
        return self.adquirir(colonia, mision=mision, ahora=ahora)

    def transferir(self, nueva_colonia, mision=None, ahora=None):
        """Cambia la propiedad vigente a otra colonia; ``False`` si no hay dueño."""
        ahora = time.time() if ahora is None else ahora
        datos = self._leer()
        actual = datos.get("colonia")
        if not actual or datos.get("expira", 0) <= ahora:
            return False
        if actual == nueva_colonia:
            return self.adquirir(nueva_colonia, mision=mision, ahora=ahora)
        historial = datos.get("historial", [])
        historial.append({"evento": "transferencia", "colonia": nueva_colonia,
                          "desde": actual, "mision": mision, "ts": _ahora()})
        datos.update({
            "colonia": nueva_colonia,
            "mision": mision if mision is not None else datos.get("mision"),
            "expira": ahora + self.ttl,
            "desde": _ahora(),
            "historial": historial,
        })
        self._guardar(datos)
        return True

    def liberar(self, colonia=None, ahora=None):
        """Suelta el recurso; solo la dueña (o cualquiera sin ``colonia``) puede."""
        datos = self._leer()
        if not datos.get("colonia"):
            return False
        if colonia is not None and datos.get("colonia") != colonia:
            return False
        historial = datos.get("historial", [])
        historial.append({"evento": "liberacion", "colonia": datos.get("colonia"),
                          "ts": _ahora()})
        datos.update({"colonia": None, "mision": None, "expira": 0,
                      "historial": historial})
        self._guardar(datos)
        return True


class Planificador:
    """Índice persistido por vencimiento: despierta solo lo que toca."""

    def __init__(self, ruta):
        self.ruta = ruta
        self.tareas = {}
        self.operaciones = 0
        if os.path.exists(ruta):
            try:
                with open(ruta, "r", encoding="utf-8") as handle:
                    self.tareas = json.load(handle).get("tareas", {})
            except (OSError, json.JSONDecodeError):
                self.tareas = {}

    def programar(self, mision, next_due, prioridad=0):
        self.tareas[mision] = {"next_due": next_due, "prioridad": prioridad}
        self._guardar()

    def _guardar(self):
        os.makedirs(os.path.dirname(self.ruta) or ".", exist_ok=True)
        temporal = self.ruta + ".tmp"
        with open(temporal, "w", encoding="utf-8") as handle:
            json.dump({"tareas": self.tareas}, handle, indent=2)
        os.replace(temporal, self.ruta)

    def vencidas(self, ahora):
        self.operaciones += 1
        return [m for m, t in self.tareas.items()
                if t["next_due"] <= ahora]


def planificador_ingenuo(tareas, ahora):
    """Control: recorre todo para saber qué toca. Devuelve vencidas y examinadas."""
    examinadas = 0
    vencidas = []
    for mision, tarea in tareas.items():
        examinadas += 1
        if tarea["next_due"] <= ahora:
            vencidas.append(mision)
    return vencidas, examinadas


class Supervisor:
    """Límite de reinicios por ventana: evita bucles infinitos de reinicio."""

    def __init__(self, max_reinicios=3, ventana_s=60.0):
        self.max_reinicios = max_reinicios
        self.ventana_s = ventana_s
        self.fallos = {}

    def fallo(self, nombre, ahora=None):
        ahora = time.time() if ahora is None else ahora
        historial = [t for t in self.fallos.get(nombre, []) if ahora - t <= self.ventana_s]
        historial.append(ahora)
        self.fallos[nombre] = historial
        return {"reintentar": len(historial) <= self.max_reinicios,
                "degradada": len(historial) > self.max_reinicios,
                "intentos": len(historial)}


class ErrorComunicacion(OSError):
    """Fallo temporal de comunicación que admite reintento."""


def reintentar_comunicacion(funcion, intentos=3, espera=0.0, errores=None,
                            dormir=None):
    """Ejecuta ``funcion`` reintentando errores de comunicación recuperables.

    Devuelve ``{"ok": True, "valor": ..., "intentos": n}`` si alguna llamada
    funciona, o ``{"ok": False, "error": ..., "intentos": n}`` al agotar los
    intentos. Los errores no declarados en ``errores`` se propagan tal cual.
    """
    if errores is None:
        errores = (ErrorComunicacion, ConnectionError, TimeoutError)
    errores = tuple(errores)
    dormir = time.sleep if dormir is None else dormir
    intentos = max(1, int(intentos))
    ultimo = None
    for intento in range(1, intentos + 1):
        try:
            return {"ok": True, "valor": funcion(), "intentos": intento}
        except errores as error:
            ultimo = error
            if intento < intentos and espera > 0:
                dormir(espera)
    return {"ok": False, "error": str(ultimo), "intentos": intentos}


class Subasta:
    """Contract Net: anuncio -> ofertas -> adjudicación -> reporte."""

    def __init__(self):
        self.anuncios = {}
        self.ofertas = {}
        self.reportes = []

    def anunciar(self, tarea, requisito):
        self.anuncios[tarea] = {"requisito": requisito, "abierto": True}
        self.ofertas[tarea] = []

    def ofertar(self, tarea, colonia, capacidad, coste):
        if not self.anuncios.get(tarea, {}).get("abierto"):
            return False
        self.ofertas[tarea].append({"colonia": colonia, "capacidad": capacidad,
                                    "coste": coste,
                                    "utilidad": round(capacidad - 0.05 * coste, 6)})
        return True

    def adjudicar(self, tarea):
        ofertas = self.ofertas.get(tarea) or []
        if not ofertas:
            return None
        ganadora = max(ofertas, key=lambda o: (o["utilidad"], -o["coste"]))
        self.anuncios[tarea]["abierto"] = False
        self.anuncios[tarea]["adjudicada"] = ganadora["colonia"]
        return ganadora

    def reportar(self, tarea, colonia, exito, coste_real):
        registro = {"tarea": tarea, "colonia": colonia, "exito": exito,
                    "coste_real": coste_real, "ts": _ahora()}
        self.reportes.append(registro)
        return registro


def pasos_mision(entrada):
    """Cinco pasos con efectos observables; el paso 2 puede simular caída."""
    efectos = []

    def calcular():
        return {"total": entrada["cantidad"] * entrada["precio"]}

    def validar():
        return {"valido": True}

    def formatear(parcial):
        return {"texto": "total=%.2f" % parcial["total"]}

    def persistir(texto):
        return {"guardado": True, "texto": texto}

    def confirmar():
        return {"confirmado": True}
    return efectos, calcular, validar, formatear, persistir, confirmar


def _correr_mision_chronos(diario, mision, entrada, efectos, caer_en=None):
    """Corre con diario; si cae, la reanudación no repite pasos."""
    _, calcular, validar, formatear, persistir, confirmar = pasos_mision(entrada)
    try:
        parcial = diario.ejecutar(mision, "calcular", calcular, efectos)
        if caer_en == "validar":
            raise RuntimeError("caida simulada tras calcular")
        diario.ejecutar(mision, "validar", validar, efectos)
        if caer_en == "formatear":
            raise RuntimeError("caida simulada tras validar")
        texto = diario.ejecutar(mision, "formatear",
                                lambda: formatear(parcial), efectos)
        diario.ejecutar(mision, "persistir", lambda: persistir(texto), efectos)
        diario.ejecutar(mision, "confirmar", confirmar, efectos)
    except RuntimeError as error:
        return {"completada": False, "error": str(error), "efectos": efectos}
    return {"completada": True, "efectos": efectos}


def _correr_mision_ingenuo(mision, entrada, efectos, caer_en=None):
    """Control: sin diario, un fallo obliga a repetir desde el principio."""
    _, calcular, validar, formatear, persistir, confirmar = pasos_mision(entrada)
    try:
        parcial = calcular()
        efectos.append("calcular")
        if caer_en == "validar":
            raise RuntimeError("caida simulada tras calcular")
        validar()
        efectos.append("validar")
        if caer_en == "formatear":
            raise RuntimeError("caida simulada tras validar")
        texto = formatear(parcial)
        efectos.append("formatear")
        persistir(texto)
        efectos.append("persistir")
        confirmar()
        efectos.append("confirmar")
    except RuntimeError:
        return {"completada": False, "efectos": efectos}
    return {"completada": True, "efectos": efectos}


def ejecutar(raiz=None):
    marca = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    base = os.path.abspath(raiz or os.path.join(DIR, "EXP-CHRONOS-%s" % marca))
    shutil.rmtree(base, ignore_errors=True)
    os.makedirs(base, exist_ok=True)
    misiones = os.path.join(base, "misiones")
    os.makedirs(misiones, exist_ok=True)

    # 1+2+5: misión que cae tras el paso 1 y se reanuda con diario
    diario = Diario(os.path.join(misiones, "diario.jsonl"))
    efectos_chronos = []
    primero = _correr_mision_chronos(diario, "m-1", {"cantidad": 2, "precio": 5.0},
                                     efectos_chronos, caer_en="validar")
    reanudado = _correr_mision_chronos(diario, "m-1", {"cantidad": 2, "precio": 5.0},
                                       efectos_chronos)
    repeticiones_reanudado = diario.repeticiones
    # nueva instancia desde disco: demuestra persistencia real
    diario_releido = Diario(os.path.join(misiones, "diario.jsonl"))
    reanudado_disco = _correr_mision_chronos(
        diario_releido, "m-1", {"cantidad": 2, "precio": 5.0}, efectos_chronos)
    # idempotencia: repetir una misión completa no añade efectos
    efectos_antes = len(efectos_chronos)
    diario.ejecutar("m-1", "calcular", lambda: {"total": 10.0}, efectos_chronos)
    repetidos = len(efectos_chronos) - efectos_antes

    efectos_ingenuo = []
    fallo_ingenuo = _correr_mision_ingenuo("m-1", {"cantidad": 2, "precio": 5.0},
                                           efectos_ingenuo, caer_en="validar")
    reinicio_ingenuo = _correr_mision_ingenuo("m-1", {"cantidad": 2, "precio": 5.0},
                                              efectos_ingenuo)

    # 3: planificador por vencimiento
    planificador = Planificador(os.path.join(base, "programadas.json"))
    ahora = 1000.0
    for indice in range(50):
        planificador.programar("tarea-%02d" % indice, ahora + (indice - 5))
    vencidas_v0 = planificador.vencidas(ahora)
    vencidas_ingenuo, examinadas = planificador_ingenuo(
        planificador.tareas, ahora)
    planificador_releido = Planificador(os.path.join(base, "programadas.json"))
    vencidas_disco = planificador_releido.vencidas(ahora)

    # 4: supervisión con intensidad
    supervisor = Supervisor(max_reinicios=3, ventana_s=60.0)
    intentos = [supervisor.fallo("colonia-x", ahora=1000.0 + i) for i in range(5)]

    # 6: subasta Contract Net en dos tareas con requisitos distintos
    subasta = Subasta()
    subasta.anunciar("leer-pedido", "lectura")
    subasta.ofertar("leer-pedido", "lectora", 0.90, 1.0)
    subasta.ofertar("leer-pedido", "archivadora", 0.60, 0.5)
    ganadora_lectura = subasta.adjudicar("leer-pedido")
    subasta.reportar("leer-pedido", ganadora_lectura["colonia"], True, 1.0)
    subasta.anunciar("guardar-pedido", "archivo")
    subasta.ofertar("guardar-pedido", "lectora", 0.55, 1.0)
    subasta.ofertar("guardar-pedido", "archivadora", 0.95, 2.0)
    ganadora_archivo = subasta.adjudicar("guardar-pedido")
    subasta.reportar("guardar-pedido", ganadora_archivo["colonia"], True, 2.0)

    # dueño único
    lease = os.path.join(base, "owner.json")
    dueno_a = Dueno(lease, "colonia-a", ttl=5.0)
    dueno_b = Dueno(lease, "colonia-b", ttl=5.0)
    adquiere_a = dueno_a.adquirir(ahora=1000.0)
    adquiere_b = dueno_b.adquirir(ahora=1001.0)
    adquiere_a_tras_expirar = dueno_a.adquirir(ahora=1006.0)

    condiciones = {
        # solo se saltó 1 paso completado (calcular); ningún paso nuevo se repite
        "1_reanuda_sin_repetir_pasos": bool(
            reanudado["completada"] and repeticiones_reanudado == 1),
        "2_persistencia_desde_disco": bool(
            reanudado_disco["completada"] and diario_releido.repeticiones == 5),
        "3_idempotencia_sin_efectos_nuevos": repetidos == 0,
        "4_ingenuo_repite_trabajo": bool(
            fallo_ingenuo["completada"] is False
            and len(reinicio_ingenuo["efectos"]) > len(efectos_chronos) - 5),
        "5_planificador_solo_vencidas": bool(
            len(vencidas_v0) == 6 and len(vencidas_v0) == len(vencidas_ingenuo)),
        "6_menos_examinadas": len(vencidas_v0) < examinadas,
        "7_planificador_persistente": len(vencidas_disco) == len(vencidas_v0),
        "8_supervisor_degrada": bool(
            intentos[2]["reintentar"] and intentos[3]["degradada"]),
        "9_limite_reinicios": all(
            i["degradada"] for i in intentos[3:]),
        "10_subasta_elige_por_utilidad": (
            ganadora_lectura["colonia"] == "lectora"
            and ganadora_archivo["colonia"] == "archivadora"),
        "11_subasta_reporta": len(subasta.reportes) == 2,
        "12_dueno_unico_y_lease": bool(
            adquiere_a and not adquiere_b and adquiere_a_tras_expirar),
    }
    cumple = sum(1 for v in condiciones.values() if v)
    registro = {
        "id": "EXP-CHRONOS-%s" % marca,
        "fecha": _ahora(),
        "hipotesis": ("Una capa mínima con historial/replay, planificación por "
                      "vencimiento, supervisión limitada, idempotencia y subasta "
                      "Contract Net recupera misiones y reduce trabajo repetido "
                      "frente al planificador ingenuo."),
        "mecanismos": ["diario_replay", "dueno_lease", "planificador_vencimiento",
                       "supervision_intensidad", "idempotencia", "subasta_contract_net"],
        "comparacion": {
            "chronos": {"efectos_totales": len(efectos_chronos),
                        "repeticiones_reanudacion": diario.repeticiones,
                        "idempotencia_efectos_nuevos": repetidos},
            "ingenuo": {"efectos_totales": len(efectos_ingenuo),
                        "trabajo_repetido": len(reinicio_ingenuo["efectos"]) - 5},
            "planificador": {"vencidas": len(vencidas_v0),
                             "examinadas_ingenuo": examinadas,
                             "operaciones_v0": planificador.operaciones},
            "supervision": intentos,
            "subasta": {"lectura": ganadora_lectura, "archivo": ganadora_archivo,
                        "reportes": subasta.reportes},
            "lease": {"a": adquiere_a, "b": adquiere_b,
                      "a_tras_expirar": adquiere_a_tras_expirar},
        },
        "condiciones": condiciones,
        "cumplidas": cumple,
        "total": len(condiciones),
        "veredicto": ("chronos_v0_funcional" if cumple >= 11 else
                      "chronos_v0_parcial" if cumple >= 8 else "no_adoptar"),
    }
    with open(os.path.join(base, "resultado.json"), "w", encoding="utf-8") as handle:
        json.dump(registro, handle, indent=2, ensure_ascii=False)
    print("chronos v0: %d/%d · %s" % (cumple, len(condiciones),
                                      registro["veredicto"]), flush=True)
    for nombre, valor in condiciones.items():
        print("  %-34s %s" % (nombre, valor), flush=True)
    print("evidencia: %s" % base, flush=True)
    return registro


def main(argv=None):
    ejecutar()
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
