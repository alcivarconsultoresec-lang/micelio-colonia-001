# MICELIO Ω — Cierre de ciclo

**Fecha:** 8 de diciembre de 2026
**Directiva aplicada:** `DIRECTIVA_OMEGA.md` (versión canónica en el repositorio, digest SHA-256 calculado por `micelio/proposito.py`)
**Estado:** ciclo cerrado con capacidades nuevas demostradas y dos bloqueos externos documentados.

---

## 1. Propósito recuperado (III, XXI)

Se incorporó el propósito como **artefacto verificable**, no como mensaje:

- `DIRECTIVA_OMEGA.md` es la versión canónica versionada en el repositorio.
- `proposito.digest()` calcula su SHA-256; `inyectar()` produce un resumen compacto con misión, 8 cláusulas operativas y 10 categorías válidas de trabajo.
- `proposito.verificar(estado)` contrasta el digest guardado con el documento actual. Si el documento cambia sin reinyectar, la verificación falla y el motor reinyecta antes de continuar.
- La colonia v5 ya guarda `proposito` en su estado y registra **alertas de deriva por generación**.

## 2. Auditoría de la dashboard anterior (XII)

Se inspeccionó la dashboard recuperada de la v1 (`recovered/micelio-colonia-001/docs/`):

| Archivo | Tamaño | Qué hace |
|---|---|---|
| `index.html` | 9,3 KB | lee JSON con `fetch()` y pinta contadores/`innerHTML` |
| `control.html` | 13,1 KB | lanza ciclos contra el servidor local |
| `organism.html` | 7,2 KB | dibuja un mapa de esporas y castas |

**Por qué no sirve como observatorio:** muestra un solo vector (el estado de un ciclo), no distingue entrenamiento de evaluación independiente, no expone procedencia ni marca temporal de cada dato, no incluye experimentos, decisiones, reversiones, continuidad ni deriva, y su fuente es un `fetch` a un JSON generado que se reescribe cada ciclo (el histórico se pierde). Es una vista de estado, no una ventana al funcionamiento.

## 3. Construido

| Módulo | Qué aporta | Pruebas |
|---|---|---|
| `micelio/proposito.py` | digest del propósito, inyección, verificación, detección de deriva (5 tipos) y plan de acción por categorías | 9 |
| `micelio/observatorio.py` | dashboard autocontenida generada desde artefactos reales, con procedencia y marca temporal por bloque | 2 |
| `DIRECTIVA_OMEGA.md` | versión canónica del propósito en el repositorio | digest verificado |
| integración en `v5.py` | propósito inyectado en el estado, deriva medida por generación, reinyección al reanudar | suite completa |

**Alertas de deriva implementadas** (con evidencia y acción): estancamiento del holdout, brecha entrenamiento/evaluación, mejora de métrica sin cambio de capacidad, experimento repetido, experimento sin evidencia.

## 4. Ejecutado (evidencia)

```
suite completa                      -> Ran 108 tests, OK
dashboard real                      -> reportes/observatorio.html (6,8 KB) + observatorio.json
                                       0 apariciones de None, Ω presente, generación y holdout reales
interrupción + recuperación REAL    -> proceso matado en generación 6 (checkpoint guardado)
                                       reanudación: 6 -> 7 -> 8 -> 9  (continuidad demostrada)
deriva detectada en la colonia      -> brecha dev/holdout 0,32-0,42 clasificada ALTO
                                       plan: no aceptar mejoras por dev, exigir holdout
```

## 5. Estado de los 17 requisitos de misión (XX)

| # | Requisito | Estado | Evidencia |
|---|---|---|---|
| 1 | Ciclo operativo | **sí** | colonia 12 generaciones |
| 2 | Inspección del entorno | **sí** | `habitat.py` + medición real |
| 3 | Reconocer limitaciones | **sí** | deriva + informe de brecha |
| 4 | Organizar recursos | **sí** | economía 767 consumidos |
| 5 | Ejecutar experimentos | **sí** | bucle autorrecursivo 3 rondas |
| 6 | Aprender de resultados | **parcial** | 2 mecanismos conservados (+0,0106 holdout) |
| 7 | Conservar aprendizajes | **sí** | continuidad con hash + experimentos versionados |
| 8 | Evaluar capacidades nuevas | **sí** | utilidad medida antes de propagar |
| 9 | Evitar regresiones | **parcial** | suite 108 + reversión de 4 variantes |
| 10 | Recuperar estado | **sí** | interrupción → reanudación probada |
| 11 | Continuar tras interrupción | **sí** | 6 → 9 |
| 12 | Decisiones justificadas | **parcial** | registro de conservadas/revertidas |
| 13 | Autonomía demostrada | **parcial** | sin intervención humana dentro del alcance |
| 14 | Observabilidad real | **sí** | observatorio con procedencia |
| 15 | Resultados reproducibles | **sí** | semillas y manifiestos |
| 16 | Distinguir éxito de fracaso | **sí** | protocolo de verdad aplicado |
| 17 | Evolución que aumenta capacidad | **no demostrado** | hay mejora de mecanismo, no capacidad nueva general |

**La misión permanece explícitamente incompleta**. El requisito 17 no está demostrado: se mejoró un mecanismo (+0,0106 en holdout) y se conservaron capacidades, pero no existe evidencia de una capacidad nueva que antes no estuviera.

## 6. Problemas encontrados y corregidos

1. **`None` en la dashboard** — la función de procedencia imprimía bytes de un directorio (inexistente). Detectado por la propia prueba; corregido para no inventar campos.
2. **Reanudación incompleta por objetivo alcanzado** — el primer test reanudó a la misma generación objetivo y no avanzó. Reejecutado con objetivo 9: 6 → 9, continuidad verificada.
3. **`Select-Object -First` mataba procesos** en ejecuciones anteriores; ya corregido con salida a archivo.

## 7. Bloqueos externos (sin resolver)

| Bloqueo | Evidencia | Consecuencia |
|---|---|---|
| Token de GitHub inválido | `remote: Invalid username or token` al hacer push | no se publicó la rama ni se ejecutaron Actions |
| Cuota gratuita de OpenRouter agotada | `free-models-per-day` | sin consultas externas hoy; 0 USD gastados |

Ambos están fuera del control del sistema. El trabajo está versionado localmente (commits, tag, bundle verificado) y es publicable con un comando.

## 8. Siguiente ciclo (definido, no ejecutado)

1. **Cerrar la brecha dev/holdout** con presión de diversidad de capacidades medida en holdout (hoy 2 de 12 por espora).
2. **Aceptar mecanismos por media geométrica en holdout**, no por media aritmética en dev.
3. **Demostrar el requisito 17**: una capacidad que antes no existía y que se verifica en holdout.
4. **Publicar** cuando exista token válido: rama `v5-noche`, workflow `micelio-ci.yml`, publicación del observatorio como artefacto.
