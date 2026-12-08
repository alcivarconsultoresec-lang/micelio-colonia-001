# MICELIO — Informe de autonomía y autorrecursividad

**Fecha:** 8 de diciembre de 2026
**Proyecto:** `C:\Users\lefer\OneDrive\Documentos\GLOBALIA M2M\micelio\`
**Base:** runtime v3 recuperado + integraciones v4.1 (OpenRouter, tareas reales) + v4.2 (autorrecursividad, órganos, holdout)
**Evidencia cruda:** `experimentos/2026-12-08-autorrecursivo/`

---

## 1. Estado inicial

El proyecto llegó desde la recuperación de `micelio-colonia-001` con:

- 19 módulos Python del runtime v3, 39 pruebas, motor evolutivo con genoma, castas, linajes, economía y comunicación **escritos pero parcialmente desconectados**;
- una suite que **no se podía ejecutar** fuera de su entorno original (`tempfile.mkdtemp` fallaba o bloqueaba);
- sin conexión real a ninguna IA (solo un proveedor determinista);
- evaluación con 4 tareas sintéticas y **sin conjunto de validación**;
- cero mecanismos de autoobservación o automodificación.

## 2. Componentes recuperados

| Componente | Origen | Uso actual |
|---|---|---|
| `SporeEvaluator` (4 tareas) | v3 | ampliado con `salt` para separar desarrollo y holdout |
| `EvolutionEngine`, `Lineage` | v1 recuperada | linajes y herencia |
| `ResourcePool` | v3 (**estaba huérfano**) | ahora limita la reproducción (economía real) |
| `MessageBus` | v3 (**estaba huérfano**) | feromona del mejor fitness entre generaciones |
| `RoleSpecializer` | v3 (**estaba huérfano**) | clasificación de castas reutilizada, no reescrita |
| `TissueBuilder`, `chat_manager`, `control_server`, `local_ai_router` | v3 | siguen disponibles; fuera del ciclo autorrecursivo |
| `persistence.py`, `providers.py` (4 proveedores) | v4.1 | base sobre la que se construyó |

## 3. Cambios realizados

1. **Holdout real** (`evaluator.py`): parámetro `salt` (v3.1). Desarrollo = salt 0; validación = salt 1. Sin tocar el comportamiento por defecto.
2. **`arquitectura.py`** (nuevo): observación del propio código con `ast` — inventario de módulos, grafo de importaciones, módulos huérfanos, funciones duplicadas, módulos sobredimensionados — y catálogo de mecanismos mutables.
3. **`organos.py`** (nuevo): tres órganos con función ejecutable y masa crítica (planificador, homeostasis, memoria). Si no hay tejido suficiente, `missing_tissue` y **no ejecutan**.
4. **`autorecursivo.py`** (nuevo): bucle OBSERVAR → DIAGNOSTICAR → HIPOTETIZAR → DISEÑAR → AISLAR → EJECUTAR → EVALUAR → COMPARAR → CONSERVAR/REVERTIR → RECORDAR.
5. **Integración de huérfanos** en el ciclo: recursos, comunicación y roles pasan a formar parte de cada generación.
6. **Corrección de BOM UTF-8** en 11 archivos (defecto introducido por ediciones anteriores; roto para `ast` y para cualquier herramienta que lea el texto).
7. **Corrección del diseño experimental**: las variantes se comparaban con semillas distintas (medía la población inicial, no el mecanismo). Ahora es pareado: misma semilla para todas y una segunda semilla de confirmación; la nota es el promedio de ambas.

## 4. Nuevas capacidades

- **Autoobservación con evidencia:** 26 módulos, 6.633 líneas, 29 hallazgos de arquitectura.
- **Hipótesis ejecutables:** cada variante es una configuración válida de mecanismos (`seleccion`, `elitismo`, `cruce`, `mutacion_base`, `bonus_diversidad`, `presion`).
- **Aislamiento:** cada corrida usa su propio directorio y su propia memoria; la versión estable no se toca.
- **Comparación con holdout** y margen pre-registrado (`MARGEN_MEJORA = 0.002`).
- **Conservación o reversión** automática, con registro.
- **Memoria de experimentos:** las configuraciones ya probadas se reutilizan en vez de re-ejecutarse (1 reutilizada en la última corrida).
- **Órganos funcionales:** 2 de 3 operativos según la composición de castas; el estado se registra por generación.

## 5. Modelos y fuentes conectados

| Fuente | Estado | Coste |
|---|---|---|
| Determinista local (`micelio-heuristic-v1`) | **operativo por defecto** | 0 |
| OpenRouter (modelos gratuitos) | **operativo, verificado** | 0 USD (`usage: 0`, `limit_remaining: 50`) |
| Ollama local | implementado, **no instalado** en la máquina | 0 |
| Endpoint OpenAI-compatible | implementado, sin configurar | 0 (no se usa) |

Catálogo cacheado: **471 modelos, 13 gratuitos de texto** (`data/openrouter_catalog.json`).
Cadena con red: `[openrouter, deterministic]`. Cadena por defecto: `[deterministic]`.

## 6. Ciclos ejecutados

| Ciclo | Qué hizo | Resultado |
|---|---|---|
| Línea base | 10 generaciones × 16 esporas × 2 semillas | dev 0.7628 · holdout 0.7862 |
| 5 rondas autorrecursivas | 10 variantes evaluadas, 1 reutilizada | 2 conservadas, 8 revertidas |
| Ciclos con IA externa | 2 y 3 generaciones × 3 esporas (OpenRouter) | un genoma 9/9 = **1.0000** con `nvidia/nemotron-3-ultra-550b-a55b:free` |
| Colonia determinista | 12 generaciones | best 0.7119 → 0.7471 (+0.0351) |

## 7. Resultados cuantitativos

**Mejora conservada por el bucle autorrecursivo:**

```
línea base   dev 0.762755   holdout 0.786170
config final dev 0.782986   holdout 0.800699
delta        dev +0.020231  holdout +0.014529
```

- Configuración final: `seleccion=elitista · elitismo=1 · cruce=True · mutacion_base=0.05 · bonus_diversidad=0.0 · presion=0.1`.
- La mejora es de **mecanismo**, no de parámetro de prompt: activa cruce genético y reduce el elitismo de 2 a 1.
- Duración del bucle completo: **15,8 s**. 76 pruebas en verde.

**Órganos (última generación registrada):** planificador y memoria **operativos**, homeostasis `missing_tissue` por falta de castas estabilizadoras/exploradoras en esa población. La cobertura varió entre 2/3 y 3/3 según generación: el estado depende del tejido real, no de una etiqueta.

**Economía:** el presupuesto limita la reproducción — 14 hijas en la generación 1, 11 en la 2, 5 sostenidas desde la 3 (regeneración 30, coste 6). 300 unidades consumidas en la corrida de prueba.

**Comunicación:** 7 transferencias horizontales de capacidad y feromona estabilizada en ~1,56 (señal de fitness con decaimiento 0,5).

## 8. Mejoras conservadas

| Ronda | Delta holdout | Cambio |
|---|---|---|
| 1 | +0.002116 | `mutacion_base` 0.10 → 0.05 |
| 2 | +0.012413 | `elitismo` 2 → 1 y `cruce` False → True |

## 9. Cambios revertidos

8 variantes rechazadas, entre ellas: `seleccion=diversidad` con `bonus_diversidad=0.12`, `presion=0.35`, `seleccion=torneo` combinada con mutación alta, y `cruce=True` con `elitismo=3`. Ninguna superó el margen de +0.002 en holdout. Registro completo en `estado.json` y `BITACORA.md`.

## 10. Problemas pendientes

1. **OpenRouter es intermitente en el plan gratuito:** en las últimas corridas 7 de 9 llamadas devolvieron 429 del proveedor *upstream* (no de la cuota propia: la cuenta sigue en 0 de gasto). El sistema lo trata como `sin medir`, nunca como cero.
2. **La integración de IA no está dentro del bucle autorrecursivo:** se probó end-to-end por separado (`llm_evolution`), no en cada generación. Falta conectar el proveedor al ciclo para que las esporas usen IA externa de forma sostenida.
3. **Banco de evaluación pequeño:** 4 tareas sintéticas con 3 parámetros de genoma. El techo de mejora llega rápido; ampliarlo es el siguiente salto real.
4. **`organo_homeostasis` falla por composición:** depende de castas que la selección no siempre conserva. Es correcto como mecanismo, pero conviene una política de diversidad de castas.
5. **BOM:** corregido, pero conviene añadir una comprobación al arranque para no reintroducirlo.
6. **Python no está instalado en el sistema anfitrión:** el proyecto se ejecuta con el intérprete del entorno. Para autonomía real fuera de él hace falta Python 3.10+ instalado.

## 11. Instrucciones para reanudar

```powershell
$py = "C:\Users\lefer\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"
cd "C:\Users\lefer\OneDrive\Documentos\GLOBALIA M2M\micelio"

# 1. Verificar el estado
& $py -m unittest discover -s tests          # 76 pruebas
& $py -m compileall -q micelio

# 2. Autoobservación
& $py -c "from micelio import arquitectura; print(arquitectura.diagnosticar('.'))"

# 3. Bucle autorrecursivo (reanudable: conserva memoria.json)
& $py -m micelio.autorecursivo --rondas 5 --generaciones 10 --poblacion 16 --presupuesto 240

# 4. IA externa (opcional, requiere OPENROUTER_API_KEY en el entorno)
$env:MICELIO_ALLOW_NETWORK = "1"
& $py -m micelio.llm_evolution --generations 2 --population 3

# 5. Colonia completa
& $py -m micelio.cli bench --workdir "./.runs/b" --generations 12 --evidence-dir "./.runs/evidence"
```

**Cómo se reanuda el bucle sin repetir trabajo:** `memoria.json` guarda las configuraciones ya probadas; al relanzar, se reutilizan sus resultados en lugar de volver a ejecutarlas. Las rondas se escriben en `ronda-NN.json`, así que un corte no pierde evidencia.

**Regla de decisión:** una variante se conserva solo si mejora el holdout promedio de dos semillas en al menos **+0.002**. Si no, se revierte y queda registrada. Ese umbral se fija antes de medir y no se reinterpreta después.
