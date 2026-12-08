# MICELIO v3 — runtime de colonia evolutiva

Runtime recuperado de `micelio-colonia-001` y extendido para ser **ejecutable,
evaluable y contable** sin depender de la red ni de un proveedor de IA.

## Qué incluye

| Capa | Archivo | Origen |
|---|---|---|
| Motor evolutivo original | `micelio/evolution_engine.py` | **recuperado** del repo original, sin cambios |
| Castas y organización | `micelio/role_specializer.py`, `micelio/tissue_builder.py` | **recuperado** |
| Sentidos y recursos | `micelio/mobile_senses.py` | **recuperado** |
| Router IA híbrido | `micelio/local_ai_router.py` | **recuperado** |
| Autocodificación y construcción | `micelio/autocoder.py`, `micelio/construction_manager.py` | **recuperado** |
| Interfaz viva | `micelio/control_server.py`, `micelio/chat_manager.py` | **recuperado** |
| Linajes y herencia | `micelio/lineage.py` | **nuevo** (rellena el "linaje" vacío de la colonia 001) |
| Economía por unidad/generación | `micelio/economy.py` | **nuevo** |
| Comunicación entre unidades | `micelio/communication.py` | **nuevo** (mensajes, feromonas, herencia horizontal) |
| Distribución de recursos | `micelio/resources.py` | **nuevo** (pool finito, escasez, alertas) |
| Evaluación objetiva por desempeño | `micelio/evaluator.py` | **nuevo** (sustituye el fitness por proveedor) |
| Cerebro offline determinista | `micelio/brain.py` | **nuevo** |
| Colonia v3 | `micelio/colony.py` | **nuevo** (`ColonyEngine(EvolutionEngine)`) |
| CLI | `micelio/cli.py` | **nuevo** |

El formato de estado es **compatible** con el original (`memory/colony_state.json`,
`episodes.jsonl`, `output/*.json`, `docs/data/*.json`): se puede adoptar una colonia
existente sin migración destructiva.

## Instalación

Sólo requiere Python 3.10+ y `requests` (sólo si se usa `local_ai_router`):

```powershell
python -m pip install -r requirements-original.txt   # opcional
```

No hace falta ninguna dependencia para el ciclo offline.

## Uso rápido

Desde `micelio/runtime`:

```powershell
# experimento de 8 generaciones con evidencia
python -m micelio.cli bench --workdir ..\lab\colonia-v3 --generations 8 --evidence-dir ..\evidence

# ejecutar ciclos sobre una colonia existente
python -m micelio.cli run --repo ..\lab\colonia-v3 --cycles 3

# adoptar el estado vivo de la colonia 001 y continuarlo
python -m micelio.cli import-live --repo ..\lab\colonia-001-revival `
  --source ..\evidence\colonia-001-state-live-2026-11-05.json
python -m micelio.cli run --repo ..\lab\colonia-001-revival --cycles 3

# estado, linajes y economía
python -m micelio.cli status --repo ..\lab\colonia-v3
python -m micelio.cli lineage --repo ..\lab\colonia-v3
python -m micelio.cli economy --repo ..\lab\colonia-v3

# órganos recuperados (sentidos, autocoder, construcción)
python -m micelio.cli organism --repo ..\lab\colonia-v3

# invariantes
python -m micelio.cli verify --repo ..\lab\colonia-v3
```

## Comunicación y recursos

- **Bus de mensajes** (`memory/communication.jsonl`): alertas de energía, ofertas de
  capacidad y broadcasts. Cada mensaje tiene TTL; las esporas leen su buzón por ciclo.
- **Herencia horizontal**: una élite comparte su capacidad más rara y las esporas con
  exploración alta pueden aprenderla (determinista por semilla). Esto complementa la
  herencia vertical padre→hijo del linaje.
- **Feromonas** (`memory/pheromones.json`): canales por casta con depósito y decaimiento;
  son la memoria química de la colonia.
- **Pool de recursos** (`memory/resources.json`): 120 de capacidad, +30 por ciclo, 6 por
  espora hija. Se reparte por casta y desempeño (exploradora > estabilizadora), y si una
  espora queda por debajo del umbral se emite una alerta. La escasez limita la
  reproducción; no mata esporas.

## Pruebas

```powershell
cd micelio\runtime
$env:PYTHONPATH = "$PWD;<workspace>\eval\tools"
python -m unittest discover -s tests -t . -v
```

**38 pruebas**: linajes/herencia, economía, evaluador (determinismo, cotas, adquisición),
colonia (ciclo completo, límites, diversidad, determinismo, adopción de estado, paridad
con el motor original), comunicación (buzón, TTL, feromonas, herencia horizontal),
recursos (reparto, escasez, persistencia), CLI y órganos recuperados.

## Cómo evoluciona una generación

1. Se elige padre entre élites y se prioriza la casta subrepresentada.
2. Mutación determinista con cotas `SAFE_LIMITS`; el hijo **hereda** capacidades y
   memoria del linaje; con probabilidad 0.35 la mutación se dirige a una casta ausente.
3. Se **evalúa por desempeño** en cuatro tareas deterministas (bandido, estabilidad,
   planificación, cooperación). El proveedor de IA no influye en el puntaje.
4. Cada tarea superada desbloquea una capacidad que se registra en el linaje.
5. Selección multicriterio: evaluación + balance de estrategia + novedad + economía +
   diversidad de castas + plaza de investigación; el mejor evaluado nunca se descarta.
6. Se registra economía por espora: existencia, inferencia (tokens), evaluación,
   contribución a descendientes y valor de investigación de capacidades.
7. Se escriben episodios, métricas, linaje y libro mayor; los módulos recuperados de
   roles y tejidos/órganos actualizan la organización.

## Determinismo

Los IDs de espora y las mutaciones derivan de `sha1(parent|cycle|index)`, no del
reloj. Dos ejecuciones con el mismo estado inicial producen la misma secuencia
(probado en `test_determinismo`).

## Evaluación externa (tareas reales)

`ColonyEngine(external_evaluator=fn)` permite que un evaluador externo (p. ej. el GRADER
de tareas reales) module el fitness: `score = (1−w)·sintético + w·real`, con
`MICELIO_EXTERNAL_WEIGHT` (0,5 por defecto). El resultado queda en
`evaluation.external` y el sintético se conserva en `evaluation.synthetic_score`.
Si el evaluador falla, el error se aísla y el ciclo sigue con el banco sintético.

## Límites conocidos

- La evaluación es un banco de pruebas determinista, no un benchmark LLM: mide
  calidad de estrategia, no conocimiento del mundo.
- La economía es nominal: coste de existencia + tokens estimados; no hay ingreso real.
- Replicación virtual, sin despliegue externo (idéntico a `SAFE_LIMITS` original).
- El motor no sustituye a la fábrica: no ejecuta misiones; eso lo hace el puente
  `org/micelio.py` del repo de la fábrica.
