# MICELIO — Paquete para auditoría externa

**Preparado:** 2026-12-08
**Para:** auditor externo independiente
**Objeto:** revisar el proyecto MICELIO v8.1 tal como existe hoy, sin acceso a la máquina del propietario.

---

## 1. Dónde está el proyecto

**Copia de trabajo (máquina del propietario):**

```
<MICELIO>\
```

**Límite importante:** esa carpeta contiene un repositorio Git **propio de MICELIO** (`.git` dentro de `micelio\`). La carpeta padre es otro proyecto (`GLOBALIA M2M`) que **no forma parte de esta auditoría** y no debe modificarse. Trabajar solo dentro de `micelio\`.

**Repositorio canónico remoto:** `https://github.com/alcivarconsultoresec-lang/micelio-colonia-001.git`
**Estado de publicación: PUBLICADO Y VERIFICADO.** La versión auditada está en la rama
**`v8.1-auditoria`** (commit de código `676fab8c92c3356374446caeb58624e324146816`),
con 15 etiquetas y CI en verde (run `48069308037`). `main` se mantiene intacta por
contener la historia heredada de la colonia original.

Clonación directa por un tercero:

```
git clone --branch v8.1-auditoria https://github.com/alcivarconsultoresec-lang/micelio-colonia-001.git
```

El bundle local sigue disponible como respaldo de la máquina del propietario.

**Bundle (esto es lo que debe recibir el auditor):**

```
<MICELIO>\micelio-v5-noche.bundle
```

- Tamaño: ~4,5 MB · contiene **historial completo** (`git bundle verify` → “records a complete history”).
- Restauración:

```powershell
git clone micelio-v5-noche.bundle micelio-auditoria
cd micelio-auditoria
git log --oneline --decorate | Select-Object -First 30
```

- Commit auditado: **`91bc4792d018cbdb6af2f75779321a194fdcd31c`** (`feat(linaje): cuota de linaje implementada y medida (inconcluyente)`)
- 22 commits · 15 tags (`v5.0-noche` … `v8.1-linaje`) · 160 archivos versionados.

---

## 2. Estructura que debe revisar

```
micelio/
  micelio/            36 módulos Python (núcleo del sistema)
    colonizacion.py   motor ecológico: colonias, espacios, dispersión, extinción
    mundo.py          mundo abierto: tareas que mutan y se multiplican
    banco.py          banco de 12 tareas con dev/holdout por semilla
    capacidades.py    capacidades ejecutables, versionadas, con procedencia
    v5.py             colonia cognitiva (economía, transferencia, cognición externa)
    autorecursivo.py  bucle que modifica mecanismos y conserva solo lo que mejora
    arquitectura.py   autoobservación del código con ast
    organos.py        órganos con masa crítica y función ejecutable
    habitat.py        descubrimiento del entorno
    continuidad.py    paquetes de estado con hash y reanudación
    supervisor.py     proceso persistente que reinicia la colonia si muere
    providers.py / openrouter.py   proveedores de IA gratuitos (opt-in)
    persistence.py    escritura atómica con reintentos y respaldo
  tests/             15 archivos, 114 pruebas
  experimentos/      10 experimentos con semillas, resultados y decisión
  reportes/          observatorio.html + observatorio.json (dashboard real)
  arrancar-micelio.ps1 / arrancar-colonizacion.ps1   arranque Windows
  DIRECTIVA_OMEGA.md  directiva de propósito vigente
  MICELIO_*.md        informes de cada fase
```

---

## 3. Cómo ejecutarlo y verificarlo

**Requisito:** Python 3.10+. En la máquina del propietario **no está instalado**; se usó el intérprete del entorno:

```
python
```

En una máquina limpia: instalar Python desde `python.org` y ejecutar desde `micelio\`:

```powershell
python -m unittest discover -s tests -v          # suite completa
python -m micelio.colonizacion --generaciones 100 --seed 2026 --max-colonias 30 `
    --capacidades --mundo-abierto --novedad-cada 10 --base .runs/auditoria
python -m micelio.autorecursivo --rondas 3 --generaciones 10 --poblacion 12
python -m micelio.observatorio --destino reportes/observatorio.html
```

Todo es **determinista y sin red** salvo que se pase `--herramientas` (usa proveedores gratuitos, requiere `OPENROUTER_API_KEY` en el entorno; la clave **no** está en el repositorio).

---

## 4. Qué debe verificar (afirmación → cómo comprobarla)

| Afirmación del proyecto | Cómo verificarla | Resultado esperado |
|---|---|---|
| 114 pruebas pasan | `python -m unittest discover -s tests` | `Ran 114 tests, OK` |
| El ecosistema coloniza espacios nuevos | correr `micro colonizacion`, revisar `historia` | colonias 2 → N, `espacios` crece |
| El mundo es abierto (tareas nacen) | mismo comando con `--mundo-abierto --novedad-cada 10` | `tareas_mundo` 12 → más de 30 |
| La aptitud se sostiene al crecer el mundo | serie en `historial.jsonl` | aptitud estable, no colapso |
| Holdout separado del entrenamiento | `micelio/evaluator.py` (`salt`) y `banco.py` | dev y holdout distintos |
| Persistencia tras interrupción | matar el proceso y correr con `--reanudar` | continúa en la generación siguiente |
| Auto-reparación | `micelio/supervisor.py` | reinicia el hijo si muere |
| Ningún secreto en el repositorio | `git log -p` y buscador de claves | 0 `sk-or-`, 0 `ghp_` |
| El bucle autorrecursivo conserva solo lo que mejora | `experimentos/…/experimento.json` | decisiones con delta y criterio |

**Evidencia ya registrada (no hay que creerla: se puede recalcular):**

- `experimentos/nocturnos/EXP-EVOLUCION-200/` → 2 → 80 colonias, aptitud 0,4813 → 0,8240 (+71,2 %), 39 linajes, 0 extinciones.
- `EXP-MUNDO-ABIERTO/` → 12 → 47 tareas, aptitud sostenida ~0,70.
- `EXP-ESPECIALIZACION/` → sin presión 3 colonias vs 20 con presión; distancia entre campeones 0,187 → 0,327.
- `EXP-DISPERSION/` → hipótesis refutada (predictiva 5 colonias vs 30).
- `EXP-HERRAMIENTAS/` → 10 semillas pareadas, +0,0361, t=1,94 (**no significativo**).
- `EXP-LINAJE/` → cuota de linaje **inconcluyente** (1 de 3 semillas).

---

## 5. Lo que el auditor NO debe creer (limitaciones declaradas)

1. **No hay inteligencia artificial funcionando en la colonia ahora mismo.** La cognición externa está implementada y probada con una respuesta real (1,0000 en 9/9 ítems), pero la **cuota gratuita diaria de OpenRouter está agotada** y hoy no hay llamadas.
2. **El “mundo” es una simulación determinista de tareas**, no dominios reales. Las tareas son especificaciones (parámetro, objetivo, tolerancia) evaluadas aritméticamente. No es un benchmark de capacidad general.
3. **El monopolio de linaje no está resuelto:** en la colonia viva, un mismo linaje llegó a ocupar ~81 % del territorio. La cuota implementada no lo corrigió (resultado inconcluyente). Está declarado como limitación abierta.
4. **La transferencia de capacidades entre colonias es opt-in y no significativa** (+0,0361, 7/10 semillas). No se activó por defecto.
5. **No está publicado en GitHub.** No existe rama remota con este trabajo. Solo bundle local.
6. **No hay tarea programada del sistema operativo:** el sandbox denegó el registro. La persistencia real depende de un proceso supervisado o de relanzar el script; el estado sobrevive en disco y se reanuda.
7. **Un fallo real ocurrió y está documentado:** a la generación 654 el estado de 20 MB bloqueado por OneDrive mató el sistema; se corrigió con estado compacto y `historial.jsonl` append-only (v7.2).

---

## 6. Estado vivo en el momento de preparar este paquete

```
generación 2157 · 332 colonias · 127 tareas de mundo · 147 linajes
aptitud media 0,6898 · cobertura de capacidades 0,996 · proceso vivo
```

- Estado: `.runs\colonizacion-viva\estado.json` (4,18 MB) + `historial.jsonl` (append-only)
- Latido: `.runs\colonizacion-viva\heartbeat.json`
- Instantánea versionada: `experimentos\ESTADO_VIVO.json`
- Dashboard con datos reales y procedencia: `reportes\observatorio.html`

---

## 7. Preguntas concretas para el auditor

1. ¿El bucle autorrecursivo conserva mejoras por un criterio pre-registrado o por conveniencia? Revisar `micelio/autorecursivo.py` y `experimentos/*/experimento.json`.
2. ¿La métrica de aptitud mide capacidad o solo se ajusta a los objetivos del banco? Revisar `banco.py` y `mundo.py`.
3. ¿El holdout es independiente del conjunto usado para evolucionar? Revisar `SALT_DEV`/`SALT_HOLDOUT` y `evaluator.py`.
4. ¿La persistencia es realmente recuperable o solo existe un archivo? Probar interrupción + `--reanudar`.
5. ¿Hay alguna afirmación del informe que no pueda reproducirse con los comandos del punto 3?
6. ¿El código contiene dependencias ocultas, llamadas de red no declaradas o escritura fuera del proyecto?

---

## 8. Contacto y entrega

- Entregar al auditor: **`micelio-v5-noche.bundle`** (4,5 MB).
- No hace falta ninguna credencial para auditarlo: la suite y todas las corridas de evidencia funcionan sin red y sin claves.
- Si el auditor quiere replicar la parte de IA externa, el propietario debe aportar una clave propia y esperar la ventana de cuota gratuita.
