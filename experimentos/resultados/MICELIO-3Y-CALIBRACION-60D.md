# MICELIO-3Y · Calibración de 60 días

- Ejecución: [GitHub Actions #49946965426](https://github.com/alcivarconsultoresec-lang/micelio-colonia-001/actions/runs/49946965426)
- Rama: `experiment/micelio-3y`
- Horizonte: 60 días virtuales × 24 generaciones/día = 1.440 generaciones por brazo.
- Resultado de CI: pruebas y piloto completados correctamente.
- Semilla común: `20261216`.
- Límite ecológico: `max_colonias=0` (sin techo ecológico).
- Fusibles de esta calibración: 512 colonias / 128 hábitats.

## Comparación observada

| Brazo | Colonias vivas | Hábitats ocupados | Fundaciones | Extinciones | Transferencias ecológicas validadas | Capacidades exportadas en catálogo | Aptitud media final | Tiempo real |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| A · Aislamiento | 86 | 86 | 1.425 | 1.340 | 0 | 0 | 0,770551 | 50,352 s |
| B · Cooperación ecológica | 88 | 88 | 1.425 | 1.338 | 1 | 0 | 0,771432 | 46,847 s |
| C · Cooperación + transferencia | 124 | 124 | 1.425 | 1.302 | 0 | 35 | 0,766474 | 70,954 s |

## Qué ocurrió

- Los tres brazos completaron las 1.440 generaciones.
- A y B terminaron con poblaciones muy parecidas: 86 y 88 colonias.
- C terminó con 124 colonias y 35 entradas en el catálogo de capacidades/herramientas. No es una prueba de mayor inteligencia: su aptitud media final fue algo menor.
- B validó una transferencia ecológica en la generación 720: capacidad `agrupamiento`, desde `c_c47b9b` hacia `c_4b3230`. Holdout del donante: 0,584706; de la receptora: 0,871765.
- C no registró transferencias ecológicas validadas en este horizonte. Sí registró 35 capacidades exportadas por el mecanismo directo de herramientas.
- En C, las capacidades con más exportaciones fueron: `ordenamiento` (16), `tarea_007` (10), `tarea_069` (8), `tarea_088` (8), `tarea_036` (7) y `agrupamiento` (6). Las etiquetas `tarea_NNN` son identificadores del banco de tareas, no nombres semánticos de herramientas.

## Control de composición

El control independiente de composición produjo una herramienta que combina extracción y clasificación. Su verificación fue correcta (`ok=true`) sobre el caso de factura. Esto confirma que el módulo de composición ejecutable funciona; **no demuestra que una colonia haya inventado esa composición**.

## Decisión para el ensayo de tres años

C alcanzó 124 de los 128 hábitats permitidos en la calibración. Mantener 128 como fusible para el ensayo largo habría provocado una saturación demasiado temprana. El ensayo de tres años elevará el fusible operativo a 256 hábitats y 512 colonias, manteniendo `max_colonias=0`: no será un límite ecológico de diseño, sino una protección de recursos del runner.

El horizonte largo será:

- 1.095 días virtuales.
- 24 generaciones por día.
- 26.280 generaciones por brazo.
- 78.840 generaciones totales en los tres brazos.

La cooperación ecológica se revisará cada 30 días virtuales para evitar que el tablero compartido se convierta en un cuello de botella de escritura. El tablero mantendrá una ventana de 500 publicaciones recientes y un journal append-only completo.

## Límite de interpretación

El mundo actual representa tareas cognitivas y operativas (clasificación, ordenamiento, estimación, agrupamiento, optimización, anomalías, secuenciación, presupuesto, estabilidad, planificación y cooperación). Todavía no simula inventarios físicos, agua, alimentos, energía ni rutas logísticas. La misión probada es la viabilidad, expansión, especialización y cooperación de una red de comunidades ante tareas cambiantes; no una economía física completa.

Este resultado es una calibración de 60 días simulados, no evidencia de tres años de uptime real.
