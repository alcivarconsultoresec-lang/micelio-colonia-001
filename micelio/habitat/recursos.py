"""Selección honesta de hábitat para una misión de MICELIO.

Contiene la tabla de datos :data:`HABITATS` y la función :func:`elegir`.
El objetivo no es "sonar importante": es que cualquiera pueda comprobar de
dónde sale cada límite y por qué se recomienda un hábitat y no otro.

Qué está verificado y qué es supuesto
-------------------------------------
La tabla mezcla dos clases de dato, y cada hábitat las separa en las claves
``verificado`` y ``supuesto``:

* **Verificado**: límites y precios copiados de documentación oficial de
  GitHub y Vercel consultada el 2026-12-10, o mediciones ejecutadas en esta
  máquina ese mismo día. Cada dato verificado cita su fuente.
* **Supuesto**: lo que no se comprobó. Se declara como tal; no se presenta
  como hecho.

En particular: **no se ejecutó MICELIO en GitHub Actions, GitHub Pages ni
Vercel durante esta sesión**. Solo se verificaron los límites publicados y,
en local, la máquina. El estado real del CI remoto no se consultó.

Cuotas
------
Este módulo **no evade cuotas ni las maquilla**. No crea cuentas, no usa
claves, no reparte trabajo entre cuentas, no fragmenta trabajos para saltarse
topes y no sugiere ninguna de esas cosas. :func:`elegir` es una recomendación
basada en la tabla: si un requisito excede todos los límites conocidos,
devuelve ``habitat: None`` en lugar de inventar una alternativa.

Los topes cambian. Antes de confiar en un número, vuelve a consultar la
fuente citada en el hábitat correspondiente. La fecha de verificación de esta
tabla está en :data:`VERIFICADO`.
"""

VERIFICADO = "2026-12-10"

HABITATS = {
    "github_actions": {
        "nombre": "GitHub Actions · runner ubuntu-latest",
        "tipo": "ejecución por trabajos (CI y cron)",
        "procesamiento": (
            "Runner Linux x64 efímero por trabajo. En repositorios públicos: "
            "4 vCPU, 16 GB de RAM y 14 GB de SSD; en privados: 2 vCPU, 8 GB de "
            "RAM y 14 GB de SSD. Python 3.12 vía actions/setup-python. Este "
            "repositorio ya ejecuta así (.github/workflows/habitat.yml: "
            "ubuntu-latest, timeout 40 min)."
        ),
        "almacenamiento": (
            "Disco del runner (14 GB SSD), borrado al terminar el trabajo. "
            "Artefactos: 500 MB incluidos en el plan Free, con retención "
            "configurable (este repo usa 14 días). Caché: 10 GB por "
            "repositorio. El estado duradero vive fuera del runner: en la rama "
            "`estado` o en artefactos."
        ),
        "persistencia": (
            "El disco no persiste entre trabajos. Hay persistencia real solo si "
            "el propio flujo publica el estado: commit a la rama `estado` "
            "(patrón ya usado en habitat.yml) o artefactos con retención "
            "limitada. Varios trabajos concurrentes que escriban `estado` "
            "pueden pisarse; el flujo actual usa `concurrency` y "
            "`--force-with-lease`, no una transacción."
        ),
        "limites": {
            "job_max_min": 360,
            "workflow_max_dias": 35,
            "concurrencia_plan_free": 20,
            "artefactos_free": "500 MB",
            "cache_por_repo": "10 GB",
            "runners_publico": "estándar gratis e ilimitados",
            "computo_privado": "12 USD/mes incluidos; después 0,006 USD/min Linux",
        },
        "coste": {
            "publico": "0 USD: los runners estándar son gratis e ilimitados en repositorios públicos",
            "privado": (
                "12 USD/mes de cómputo incluido en el plan Free (~2.000 min "
                "Linux a 0,006 USD/min); después, 0,006 USD/min Linux. Sin "
                "método de pago, el uso se bloquea al agotar lo incluido."
            ),
            "fuente": "GitHub Docs, consultado el 2026-12-10",
        },
        "por_que": (
            "Ejecuta Python en un runner Ubuntu, tiene cron y el estado puede "
            "sobrevivir en la rama `estado`. Es el hábitat remoto natural para "
            "misiones programadas y para trabajos de hasta 6 horas."
        ),
        "advertencia": (
            "El runner es efímero y las cuotas aplican; el repositorio debe ser "
            "público para que los runners sean gratis. No se comprobó aquí que "
            "la suite completa de MICELIO pase hoy en el CI remoto."
        ),
        "seleccion": {
            "ejecuta_codigo": True,
            "persistencia_local": False,
            "persistencia_externa": True,
            "cpu_max_min": 360,
            "red_salida": True,
            "estatico": False,
            "http": False,
            "puntos": {
                "persistencia": 2,
                "cpu_alta": 3,
                "cpu_media": 3,
                "cpu_baja": 2,
                "red": 3,
                "estatico": 1,
                "http": 0,
                "defecto": 2,
            },
            "orden": 2,
        },
        "verificado": [
            "Repos públicos: 4 vCPU, 16 GB RAM, 14 GB SSD; runners estándar gratis e ilimitados (GitHub Docs, runners, 2026-12-10)",
            "Máximo 6 h por trabajo y 35 días por workflow (GitHub Docs, Actions limits, 2026-12-10)",
            "Plan Free: 12 USD/mes de cómputo incluido, 500 MB de artefactos y 10 GB de caché por repo (GitHub Docs, acciones incluidas, 2026-12-10)",
            "Cron cada 4 h, timeout 40 min y publicación en la rama `estado` en .github/workflows/habitat.yml (lectura local, 2026-12-10)",
        ],
        "supuesto": [
            "Que el remoto es público: la página del repositorio responde sin sesión (consulta 2026-12-10), pero no se consultó la configuración de visibilidad por API",
            "Que la suite y los experimentos de MICELIO pasan hoy en ese runner; no se ejecutó el CI remoto",
        ],
    },
    "github_pages": {
        "nombre": "GitHub Pages · sitio estático",
        "tipo": "hosting estático (sin ejecución)",
        "procesamiento": (
            "Ninguno propio: es un servicio de hosting de sitios estáticos "
            "(HTML, CSS y JavaScript). No ejecuta Python ni código de servidor."
        ),
        "almacenamiento": (
            "Sitio publicado de hasta 1 GB; el repositorio fuente tiene un "
            "límite recomendado de 1 GB. No hay estado de aplicación ni base de "
            "datos: solo archivos versionados."
        ),
        "persistencia": (
            "No hay persistencia de ejecución. Cada publicación reemplaza el "
            "sitio; lo único que persiste es el contenido del repositorio."
        ),
        "limites": {
            "sitio_max_gb": 1,
            "banda_mes_gb": "100 (límite suave)",
            "builds_hora": "10 (límite suave; no aplica con workflow propio de Actions)",
            "deploy_timeout_min": 10,
            "sitios_por_cuenta": "1 de usuario/organización",
        },
        "coste": {
            "publico": "0 USD en repositorios públicos con GitHub Free",
            "privado": "requiere plan Pro, Team o Enterprise; no está incluido en Free para repos privados",
            "fuente": "GitHub Docs, Pages limits, consultado el 2026-12-10",
        },
        "por_que": (
            "Publica el observatorio HTML y cualquier resultado estático sin "
            "servidor y sin coste en repos públicos. No ejecuta MICELIO: es un "
            "escaparate de lo que otro hábitat produjo."
        ),
        "advertencia": (
            "No sirve para ejecutar Python ni para guardar estado. Los 100 GB "
            "de banda y los 10 builds/hora son límites suaves: GitHub puede "
            "pedir reducir el impacto si se exceden."
        ),
        "seleccion": {
            "ejecuta_codigo": False,
            "persistencia_local": False,
            "persistencia_externa": False,
            "cpu_max_min": 0,
            "red_salida": True,
            "estatico": True,
            "http": False,
            "puntos": {
                "persistencia": 0,
                "cpu_alta": 0,
                "cpu_media": 0,
                "cpu_baja": 0,
                "red": 3,
                "estatico": 3,
                "http": 0,
                "defecto": 0,
            },
            "orden": 4,
        },
        "verificado": [
            "Sitio <= 1 GB, 100 GB/mes de banda suave, 10 builds/hora suaves, deploy con timeout de 10 min y un sitio de usuario/organización por cuenta (GitHub Docs, Pages limits, 2026-12-10)",
            "Es un servicio de hosting estático: recibe HTML, CSS y JavaScript; no ejecuta código de servidor (GitHub Docs, What is GitHub Pages, 2026-12-10)",
            "Disponible en repos públicos con Free; en privados requiere Pro/Team/Enterprise (GitHub Docs, Pages limits, 2026-12-10)",
        ],
        "supuesto": [
            "Que este repositorio no tiene Pages activado: no hay workflow de Pages en .github/workflows y no se consultó la configuración del repositorio en GitHub",
        ],
    },
    "vercel_hobby": {
        "nombre": "Vercel · plan Hobby (Functions)",
        "tipo": "serverless por petición HTTP + estáticos",
        "procesamiento": (
            "Vercel Functions con Fluid compute: 1 vCPU y 2 GB de memoria por "
            "invocación, 300 s (5 min) de duración máxima en Hobby. Cuota "
            "mensual: 4 CPU-horas de CPU activa, 360 GB-horas de memoria "
            "aprovisionada y 1.000.000 de invocaciones. El build tiene 45 min "
            "y una sola build concurrente en Hobby."
        ),
        "almacenamiento": (
            "Sistema de archivos de solo lectura, con /tmp escribible de hasta "
            "500 MB por instancia. Ese /tmp no persiste al parar la instancia. "
            "Bundle de función Python de hasta 500 MB sin comprimir. Blob: "
            "1 GB/mes incluido. Almacenamiento de deployments: 10 GB. Logs de "
            "runtime: 1 hora."
        ),
        "persistencia": (
            "No hay disco POSIX persistente: /tmp es por instancia y se pierde. "
            "Para estado duradero hay que usar Blob (1 GB incluido) o un "
            "almacén externo; eso exige integrarlo en el código y no se probó "
            "aquí."
        ),
        "limites": {
            "duracion_funcion_seg": 300,
            "memoria_gb": 2,
            "vcpu": 1,
            "cpu_activa_h_mes": 4,
            "invocaciones_mes": 1_000_000,
            "deploys_dia": 100,
            "builds_hora": 100,
            "build_max_min": 45,
            "proyectos": 200,
            "subida_estatica_mb": 100,
            "cuerpo_peticion_mb": 4.5,
        },
        "coste": {
            "plan": "0 USD/mes (Hobby)",
            "exceso": (
                "Hobby no permite comprar uso adicional: al exceder una cuota "
                "el equipo se pausa y, en general, hay que esperar 30 días. La "
                "guía de uso razonable prohíbe eludir los límites."
            ),
            "fuente": "Vercel Docs (Hobby, Limits, Pricing), consultado el 2026-12-10",
        },
        "por_que": (
            "Es el único hábitat de la tabla con endpoint HTTP gestionado y "
            "arranque por petición. Encaja en funciones cortas (menos de 5 min) "
            "y en publicar estáticos con CDN."
        ),
        "advertencia": (
            "Hobby se pausa al exceder la cuota y no se puede pagar por más uso; "
            "el estado necesita Blob o un almacén externo. No se desplegó "
            "MICELIO en Vercel: se verificaron límites, no funcionamiento."
        ),
        "seleccion": {
            "ejecuta_codigo": True,
            "persistencia_local": False,
            "persistencia_externa": True,
            "cpu_max_min": 5,
            "red_salida": True,
            "estatico": True,
            "http": True,
            "puntos": {
                "persistencia": 1,
                "cpu_alta": 0,
                "cpu_media": 0,
                "cpu_baja": 2,
                "red": 3,
                "estatico": 2,
                "http": 4,
                "defecto": 1,
            },
            "orden": 3,
        },
        "verificado": [
            "Hobby: 100 GB/mes de transferencia, 1.000.000 de peticiones CDN, 4 CPU-h de CPU activa, 360 GB-h de memoria, 1.000.000 de invocaciones y 0 USD (Vercel Pricing, 2026-12-10)",
            "Funciones Hobby: 300 s máximo, 2 GB y 1 vCPU; bundle Python de hasta 500 MB; cuerpo de petición de 4,5 MB (Vercel Docs, Functions limits, 2026-12-10)",
            "Sistema de archivos de solo lectura con /tmp escribible de hasta 500 MB, sin persistencia al parar la instancia (Vercel Docs, Runtimes, 2026-12-10)",
            "100 deployments/día, 100 builds/hora, 45 min de build, 1 build concurrente, 200 proyectos, 100 MB de subida estática, Blob 1 GB y 10 GB de deployment storage (Vercel Docs, Limits y Hobby, 2026-12-10)",
            "Hobby se pausa al exceder y no permite comprar uso; eludir límites viola la guía de uso razonable (Vercel Docs, Hobby y Fair use, 2026-12-10)",
        ],
        "supuesto": [
            "Que MICELIO cabe en una función Python de 500 MB y arranca por petición; no se probó el despliegue",
            "Que los 4 CPU-h y 360 GB-h alcanzan para el uso previsto; no se midió el consumo real",
        ],
    },
    "local_windows": {
        "nombre": "Local · Windows (esta máquina)",
        "tipo": "proceso local persistente",
        "procesamiento": (
            "Esta máquina: 4 CPU lógicas y Python 3.12.14 (CPython). Sin límite "
            "de tiempo ni de CPU impuesto por una plataforma; el techo es el "
            "hardware y la disponibilidad de la máquina."
        ),
        "almacenamiento": (
            "Disco local: 697,4 GB totales y 559,8 GB libres (medido el "
            "2026-12-10). Persistencia real entre ejecuciones."
        ),
        "persistencia": (
            "Sí, en disco local. Riesgos: la máquina puede apagarse, y la "
            "carpeta está dentro de OneDrive (sincronización, que no es una "
            "copia de seguridad verificada)."
        ),
        "limites": {
            "cpu_logicas": 4,
            "ram": "no medida (el sandbox bloqueó la consulta CIM)",
            "disco_libre_gb": 559.8,
            "cuotas_plataforma": "ninguna",
            "disponibilidad": "la de la máquina; sin alta disponibilidad",
        },
        "coste": {
            "marginal": "0 USD: hardware y electricidad ya asumidos",
            "consumo": "no medido",
            "fuente": "medición local, 2026-12-10",
        },
        "por_que": (
            "Es el único hábitat con persistencia real en disco y sin cuotas de "
            "plataforma. Sirve para desarrollo, pruebas y trabajos largos o "
            "interactivos. No es remoto: si la máquina se apaga, la misión se "
            "detiene."
        ),
        "advertencia": (
            "Depende de esta máquina encendida y conectada; no hay alta "
            "disponibilidad ni ejecución programada verificada (el Programador "
            "de tareas de Windows no se probó)."
        ),
        "seleccion": {
            "ejecuta_codigo": True,
            "persistencia_local": True,
            "persistencia_externa": False,
            "cpu_max_min": None,
            "red_salida": True,
            "estatico": False,
            "http": False,
            "puntos": {
                "persistencia": 3,
                "cpu_alta": 3,
                "cpu_media": 3,
                "cpu_baja": 2,
                "red": 2,
                "estatico": 0,
                "http": 0,
                "defecto": 3,
            },
            "orden": 1,
        },
        "verificado": [
            "Python 3.12.14 (CPython) y 4 CPU lógicas (sys.version, os.cpu_count, 2026-12-10)",
            "Windows 10.0.19045 (platform.platform, 2026-12-10)",
            "Disco de 697,4 GB totales con 559,8 GB libres en el directorio del repo (shutil.disk_usage, 2026-12-10)",
        ],
        "supuesto": [
            "La RAM instalada no se midió: la consulta CIM fue rechazada por el sandbox",
            "La disponibilidad y el consumo eléctrico no se midieron",
            "Que el Programador de tareas de Windows puede ejecutar MICELIO de forma fiable; no se probó",
        ],
    },
}

_REQUISITOS = ("persistencia", "cpu", "red", "estatico", "http", "duracion_min", "nota")

_ALIAS_CPU = {
    "baja": "baja",
    "bajo": "baja",
    "ligera": "baja",
    "ligero": "baja",
    "media": "media",
    "medio": "media",
    "alta": "alta",
    "alto": "alta",
    "pesada": "alta",
    "pesado": "alta",
}

_ALIAS_RED = {
    "salida": True,
    "egress": True,
    "out": True,
    "ambas": True,
    "si": True,
    "sí": True,
    "ninguna": False,
    "no": False,
}

_NOMBRE_CRITERIO = {
    "persistencia": "persistencia",
    "cpu_baja": "CPU baja",
    "cpu_media": "CPU media",
    "cpu_alta": "CPU alta",
    "red": "red",
    "estatico": "publicación estática",
    "http": "endpoint HTTP",
}


def _clase_por_minutos(minutos):
    """Clasifica una duración en minutos como ``baja``, ``media`` o ``alta``."""
    if minutos is None:
        return None
    if minutos <= 0:
        return None
    if minutos <= 5:
        return "baja"
    if minutos <= 60:
        return "media"
    return "alta"


def _normalizar(mision):
    """Valida y normaliza los requisitos de la misión.

    Acepta solo las claves documentadas; una clave desconocida es un error,
    no algo que se ignora en silencio.
    """
    if mision is None:
        mision = {}
    if not isinstance(mision, dict):
        raise TypeError("mision debe ser un dict, no %s" % type(mision).__name__)

    desconocidos = sorted(set(mision) - set(_REQUISITOS))
    if desconocidos:
        raise ValueError(
            "requisitos desconocidos: %s; aceptados: %s"
            % (", ".join(desconocidos), ", ".join(_REQUISITOS))
        )

    persistencia = mision.get("persistencia", False)
    if not isinstance(persistencia, bool):
        raise TypeError("persistencia debe ser bool, no %s" % type(persistencia).__name__)

    estatico = mision.get("estatico", False)
    if not isinstance(estatico, bool):
        raise TypeError("estatico debe ser bool, no %s" % type(estatico).__name__)

    http = mision.get("http", False)
    if not isinstance(http, bool):
        raise TypeError("http debe ser bool, no %s" % type(http).__name__)

    red_valor = mision.get("red", False)
    if isinstance(red_valor, bool):
        red = red_valor
    elif isinstance(red_valor, str):
        clave = red_valor.strip().lower()
        if clave not in _ALIAS_RED:
            raise ValueError(
                "red debe ser bool, 'salida' o 'ambas'; recibido %r" % red_valor
            )
        red = _ALIAS_RED[clave]
    else:
        raise TypeError("red debe ser bool o str, no %s" % type(red_valor).__name__)

    duracion = mision.get("duracion_min")
    if duracion is not None:
        if isinstance(duracion, bool) or not isinstance(duracion, (int, float)):
            raise TypeError("duracion_min debe ser un número o None")
        if duracion < 0:
            raise ValueError("duracion_min no puede ser negativo")
        duracion = float(duracion)

    cpu_valor = mision.get("cpu")
    if cpu_valor is None or cpu_valor is False:
        minutos = duracion
        clase_cpu = _clase_por_minutos(duracion) if duracion is not None else None
    elif cpu_valor is True:
        clase_cpu = _clase_por_minutos(duracion) if duracion is not None else "media"
        minutos = duracion
    elif isinstance(cpu_valor, (int, float)):
        minutos = float(cpu_valor)
        clase_cpu = _clase_por_minutos(minutos)
    elif isinstance(cpu_valor, str):
        clave = cpu_valor.strip().lower()
        if clave not in _ALIAS_CPU:
            raise ValueError(
                "cpu debe ser 'baja', 'media', 'alta' o minutos; recibido %r"
                % cpu_valor
            )
        clase_cpu = _ALIAS_CPU[clave]
        if duracion is not None:
            clase_cpu = _clase_por_minutos(duracion)
        minutos = duracion
    else:
        raise TypeError("cpu debe ser bool, número o str, no %s" % type(cpu_valor).__name__)

    return {
        "persistencia": persistencia,
        "cpu": clase_cpu,
        "minutos": minutos,
        "red": red,
        "estatico": estatico,
        "http": http,
        "nota": mision.get("nota"),
    }


def _motivo_descarte(datos, req):
    """Devuelve el motivo por el que un hábitat no puede cumplir, o ``None``."""
    sel = datos["seleccion"]
    if req["http"] and not sel["http"]:
        return "no expone un endpoint HTTP público estable"
    if not sel["ejecuta_codigo"]:
        if req["http"] or req["persistencia"] or req["cpu"] or not req["estatico"]:
            return "solo publica archivos estáticos: no ejecuta Python ni guarda estado"
    minutos = req["minutos"]
    if minutos is None and req["cpu"] == "media":
        minutos = 6.0  # "media" significa más de 5 min
    if minutos is None and req["cpu"] == "alta":
        minutos = 61.0  # "alta" significa más de 60 min
    if minutos is not None and sel["cpu_max_min"] is not None:
        if minutos > sel["cpu_max_min"]:
            return "su máximo es %s min y la misión pide al menos %s min" % (
                sel["cpu_max_min"],
                int(minutos) if float(minutos).is_integer() else minutos,
            )
    if req["persistencia"] and not (
        sel["persistencia_local"] or sel["persistencia_externa"]
    ):
        return "no ofrece persistencia (ni disco ni almacén externo)"
    if req["red"] and not sel["red_salida"]:
        return "no tiene red de salida"
    return None


def _etiqueta(criterio, datos):
    """Texto legible para un criterio cumplido."""
    sel = datos["seleccion"]
    if criterio == "persistencia":
        if sel["persistencia_local"]:
            return "persistencia real en disco"
        return "persistencia externa (git/artefactos o Blob)"
    if criterio.startswith("cpu_"):
        clase = criterio.split("_", 1)[1]
        if sel["cpu_max_min"] is None:
            return "CPU %s (sin límite de plataforma)" % clase
        return "CPU %s (hasta %s min)" % (clase, sel["cpu_max_min"])
    if criterio == "red":
        return "red de salida"
    if criterio == "estatico":
        return "publicación estática"
    if criterio == "http":
        return "endpoint HTTP gestionado"
    return "sin requisitos declarados"


def elegir(mision):
    """Elige el hábitat que mejor cumple los requisitos de una misión.

    Parámetros
    ----------
    mision : dict
        Requisitos. Claves aceptadas (todas opcionales):

        ``persistencia`` (bool)
            El estado debe sobrevivir entre ejecuciones.
        ``cpu`` (bool, str o número)
            ``"baja"`` (<= 5 min), ``"media"`` (<= 60 min), ``"alta"`` (> 60
            min) o minutos estimados. ``True`` equivale a ``"media"``.
        ``duracion_min`` (número)
            Duración estimada; si se indica, manda sobre la clase de ``cpu``.
        ``red`` (bool o str)
            Necesita red de salida (``"salida"``/``"ambas"``) o no.
        ``estatico`` (bool)
            La misión consiste en publicar contenido estático.
        ``http`` (bool)
            La misión necesita un endpoint HTTP público.
        ``nota`` (str)
            Texto libre que se conserva en la salida.

    Devuelve
    --------
    dict
        ``habitat`` (clave de :data:`HABITATS` o ``None``), ``nombre``,
        ``justificacion``, ``cumple``, ``alternativas``, ``descartados``,
        ``fecha_verificacion`` y ``mision`` (los requisitos normalizados).
        Si ningún hábitat cumple, ``habitat`` es ``None`` y la justificación
        lo dice; no se inventa una salida.

    Ejemplos
    --------
    >>> elegir({"persistencia": True})["habitat"]
    'local_windows'
    >>> elegir({"cpu": "alta", "red": True})["habitat"]
    'github_actions'
    >>> elegir({"estatico": True})["habitat"]
    'github_pages'
    >>> elegir({"http": True, "cpu": 2})["habitat"]
    'vercel_hobby'

    Nota honesta: la recomendación no crea cuentas, no usa claves y no
    esquiva cuotas. Si el requisito no cabe, lo dice.
    """
    req = _normalizar(mision)

    criterios = []
    if req["persistencia"]:
        criterios.append("persistencia")
    if req["cpu"]:
        criterios.append("cpu_" + req["cpu"])
    if req["red"]:
        criterios.append("red")
    if req["estatico"]:
        criterios.append("estatico")
    if req["http"]:
        criterios.append("http")

    viables = []
    descartados = []
    for clave, datos in HABITATS.items():
        motivo = _motivo_descarte(datos, req)
        if motivo is not None:
            descartados.append(
                {"habitat": clave, "nombre": datos["nombre"], "motivo": motivo}
            )
            continue
        if criterios:
            puntos = sum(datos["seleccion"]["puntos"].get(c, 0) for c in criterios)
        else:
            puntos = datos["seleccion"]["puntos"].get("defecto", 0)
        viables.append(
            {
                "habitat": clave,
                "nombre": datos["nombre"],
                "puntos": puntos,
                "orden": datos["seleccion"]["orden"],
                "datos": datos,
            }
        )

    viables.sort(key=lambda v: (-v["puntos"], v["orden"]))

    if not viables:
        detalle = (
            ", ".join(_NOMBRE_CRITERIO.get(c, c) for c in criterios)
            if criterios
            else "sin datos suficientes"
        )
        return {
            "habitat": None,
            "nombre": None,
            "justificacion": (
                "Ningún hábitat de la tabla cumple los requisitos: %s. "
                "No se propone evadir cuotas ni usar cuentas adicionales; "
                "hay que reducir el requisito o usar otro proveedor." % detalle
            ),
            "cumple": [],
            "alternativas": [],
            "descartados": descartados,
            "fecha_verificacion": VERIFICADO,
            "mision": req,
        }

    elegido = viables[0]
    datos = elegido["datos"]

    partes = [datos["por_que"]]
    if criterios:
        partes.append(
            "Cumple: %s."
            % ", ".join(_etiqueta(c, datos) for c in criterios)
        )
    else:
        partes.append("Sin requisitos declarados: se prefiere por coste y simplicidad.")
    partes.append("Advertencia: %s" % datos["advertencia"])

    alternativas = [
        {
            "habitat": v["habitat"],
            "nombre": v["nombre"],
            "puntos": v["puntos"],
            "nota": v["datos"]["advertencia"],
        }
        for v in viables[1:]
    ]

    return {
        "habitat": elegido["habitat"],
        "nombre": elegido["nombre"],
        "justificacion": " ".join(partes),
        "cumple": [_etiqueta(c, datos) for c in criterios] or ["sin requisitos"],
        "alternativas": alternativas,
        "descartados": descartados,
        "fecha_verificacion": VERIFICADO,
        "mision": req,
    }


if __name__ == "__main__":
    import json

    for ejemplo in (
        {"persistencia": True},
        {"cpu": "alta", "red": True},
        {"estatico": True},
        {"http": True, "cpu": 2},
    ):
        print(json.dumps(elegir(ejemplo), ensure_ascii=False, indent=2))
