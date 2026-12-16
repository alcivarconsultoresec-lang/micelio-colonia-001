# MICELIO

Sistema experimental de colonias digitales: esporas con genoma y capacidades que
se reproducen, compiten, cooperan, se especializan y colonizan espacios nuevos.
El entorno evoluciona con ellas: las tareas del mundo mutan y se multiplican.

Este repositorio es **autocontenido y determinista**. No necesita red, ni claves,
ni servicios externos para ejecutar el sistema, las pruebas o los experimentos.

---

## Requisitos

- Python **3.10 o superior** (solo biblioteca estándar, sin dependencias externas).
- Windows, Linux o macOS.

En Windows, si el comando `python` no existe, instalar desde
<https://www.python.org/downloads/windows/> marcando *Add python.exe to PATH*.

## La colonia vive en GitHub (no en una computadora)

El workflow **`Colonia núcleo`** (`.github/workflows/colonia-nucleo.yml`) ejecuta la
colonia **cada 2 horas**, sin depender de ninguna máquina personal:

1. restaura el estado desde la rama **`estado`** (`scripts/ci_estado.py restaurar`);
2. avanza generaciones con presupuesto de tiempo (`--max-segundos`);
3. genera el observatorio desde el estado real;
4. publica el estado comprimido de vuelta en la rama `estado`.

La rama `estado` se reescribe con **un solo commit** (amend) para que el
repositorio no crezca con el tiempo. Contiene `estado.json.gz`,
`historial.jsonl.gz`, `resumen.json`, `index.html` y un `LEEME.md`.

**Para ver la colonia en el navegador** (una sola vez, requiere al propietario):
*Settings → Pages → Source: Deploy from a branch → Branch `estado` → carpeta `/`*.
Queda pública en `https://alcivarconsultoresec-lang.github.io/micelio-colonia-001/`.

Inspección sin clonar:

```
git clone --branch estado https://github.com/alcivarconsultoresec-lang/micelio-colonia-001.git estado-colonia
python -c "import gzip,json;print(json.load(gzip.open('estado-colonia/estado.json.gz'))['generacion'])"
```

## Ejecutar las pruebas

```powershell
python -m unittest discover -s tests -v
```

Resultado esperado: **114 pruebas OK**.

## Ejecutar una colonia

```powershell
python -m micelio.colonizacion --generaciones 100 --seed 2026 --max-colonias 30 `
    --capacidades --mundo-abierto --novedad-cada 10 --base .runs/auditoria
```

Salida por generación: colonias, espacios ocupados, fundaciones, extinciones y
aptitud media. El estado queda en `.runs/auditoria/estado.json` y el historial
completo, sin reescrituras, en `.runs/auditoria/historial.jsonl`.

Reanudar tras una interrupción:

```powershell
python -m micelio.colonizacion --reanudar --generaciones 200 --base .runs/auditoria
```

## Reproducir los experimentos

Cada experimento de `experimentos/nocturnos/` contiene `experimento.json` con
hipótesis, diseño, semillas, resultados, conclusión y decisión, además de los
estados crudos con los que se calculó.

```powershell
python -m micelio.colonizacion --generaciones 200 --seed 2026 --max-colonias 80 `
    --capacidades --mundo-abierto --base .runs/evolucion
```

Comprobar la curva en el historial:

```powershell
python -c "import json;h=json.load(open('.runs/evolucion/estado.json',encoding='utf-8'))['historia'];print([(x['generacion'],x['colonias'],round(x['aptitud_media'],4)) for x in h[::50]])"
```

## Bucle autorrecursivo (el sistema modifica sus propios mecanismos)

```powershell
python -m micelio.autorecursivo --rondas 3 --generaciones 10 --poblacion 12
```

Conserva una variante de mecanismo solo si mejora el conjunto de validación
(*holdout*) por encima de un margen pre-registrado; si no, la revierte y deja
registro de la negativa.

## Estructura

```
micelio/         colonización, mundo abierto, banco de tareas, capacidades,
                 economía, órganos, autoobservación, persistencia y hábitat
                 cooperativo con necesidades, ofertas, transferencia y feedback
tests/           pruebas unitarias y de integración (ver CI para el total vigente)
experimentos/    experimentos con semillas, resultados y decisiones
reportes/        observatorio.html generado desde artefactos reales
arrancar-micelio.ps1 / arrancar-colonizacion.ps1   arranque en Windows
DIRECTIVA_OMEGA.md   directiva de propósito vigente
```

## Documentos de auditoría

- `docs/COOPERACION-001.md` — ciclo de cinco saltos de cooperación entre colonias.
- `docs/COOPERACION-ECOLOGICA-002.md` — conexión de cooperación con selección y evolución en `micelio/colonizacion.py`.
- `docs/MICROLENGUAJE-001.md` — transferencia declarativa y extensión de lenguajes.
- `AUDITORIA_EXTERNA_HANDOFF.md` — ubicación, verificación y limitaciones.
- `AUDITORIA_PUBLICACION_GITHUB.md` — qué se publicó y cómo comprobarlo.
- `MICELIO_AUTONOMY_NIGHT_REPORT.md`, `MICELIO_OMEGA_REPORT.md`,
  `MICELIO_V5_COGNITIVE_EVOLUTION.md`, `CAMBIOS_V4.md` — informes por fase.

## Limitaciones conocidas (declaradas, no ocultas)

1. **Sin IA activa por defecto.** La integración con proveedores gratuitos existe
   y fue probada con una respuesta real, pero la cuota gratuita se agota y el
   sistema funciona con su proveedor determinista.
2. **El mundo es una simulación determinista** de tareas (parámetro, objetivo,
   tolerancia). No es un benchmark de capacidad general.
3. **Monopolio de linaje sin resolver:** un linaje puede ocupar la mayor parte
   del territorio. La cuota implementada resultó inconcluyente.
4. **Transferencia de capacidades entre colonias** implementada pero no
   significativa en la replicación (+0,0361, 7/10 semillas); queda desactivada.
5. La aptitud mide el ajuste a los objetivos del banco, **no inteligencia**.

## Integridad

- Sin secretos ni credenciales en el árbol.
- Las rutas del árbol actual son relativas (no dependen de la máquina de origen).
- Estado vivo y bundles están excluidos del control de versiones por ser
  artefactos de ejecución.

## Licencia

Sin licencia declarada. Uso privado del propietario; contactar antes de
redistribuir.
