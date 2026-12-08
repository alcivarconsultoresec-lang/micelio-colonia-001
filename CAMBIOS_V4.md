# MICELIO v4 — registro de reparación y estado

**Fecha:** 8 de diciembre de 2026
**Base:** runtime v3 recuperado de `micelio-colonia-001` (copia local en `ChatGPT\New project\micelio\runtime`).
**Regla de la misión aplicada:** reparar antes de reconstruir. No se reescribió la arquitectura; se arreglaron los puntos que impedían ejecutar, medir y cambiar de modelo.

---

## 1. Qué estaba roto (con evidencia)

| # | Defecto | Cómo se manifestaba | Estado |
|---|---|---|---|
| 1 | Los tests dependían de `tempfile.mkdtemp` y de `%TEMP%` | La suite se colgaba o daba 33 `PermissionError`; el "38/38 en verde" del expediente nunca fue reproducible | **reparado** |
| 2 | Escritura atómica sin reintentos sobre OneDrive | `os.replace` fallaba con `WinError 5` a mitad del ciclo evolutivo | **reparado** |
| 3 | Fallback de IA silencioso | Si todos los proveedores fallaban, el ciclo seguía con texto sintético y reportaba éxito | **reparado** (ahora `degraded=True` + `attempts`, o excepción en modo estricto) |
| 4 | IA como punto único de fallo | El proveedor estaba cableado (`local_ai_router` o nada) | **reparado** (`micelio/providers.py`, cadena intercambiable) |
| 5 | Fuga de descriptor en `colony.py` | `ResourceWarning` en cada corrida de tests | **reparado** |

## 2. Qué se añadió

- **`micelio/providers.py`** — interfaz `Provider` + registro con tres implementaciones:
  - `deterministic` (local, coste 0, sin red) — activo por defecto;
  - `ollama` (modelos abiertos en `127.0.0.1:11434`) — se activa con `MICELIO_ALLOW_NETWORK=1`;
  - `openai_compatible` (cualquier endpoint OpenAI) — requiere `MICELIO_OPENAI_URL` y red autorizada.
  - `probe_all()` permite auditar disponibilidad sin generar texto ni gastar cuota.
- **`micelio/persistence.py`** — escritura atómica única con reintentos (`.tmp` + `os.replace` tolerante a bloqueos).
- **`tests/test_providers.py`** — 8 pruebas del contrato económico y de fallo.
- **`tests/helpers.py: fresh_dir()`** — directorios de prueba deterministas bajo `.test-tmp/` (portables).

## 3. Verificación ejecutada (no documentada: ejecutada)

```
python -m unittest discover -s tests        ->  Ran 47 tests, OK
python -m micelio.cli verify --repo ...     ->  invariantes OK (comunicación, recursos)
python -m micelio.cli run --cycles 3        ->  generaciones 2..4, best 0.727338 -> 0.729283,
                                                capabilities_transferred=1, role_diversity=3
python -m micelio.cli bench --generations 12 ->  best 0.711941 -> 0.747065 (mejora +0.035124)
                                                max_generation 8, max_depth 7, 5 castas,
                                                4 capacidades distintas, coste interno 18 c
```

Evidencia del bench: `.runs/evidence/bench-*.md` y `.json`.

**Lectura honesta del resultado:** la colonia mejora y luego se meseta (generaciones 5–6 y 9–12 sin delta). Eso es un resultado real, no un fallo de ejecución: el banco actual tiene 4 tareas y el genoma solo controla 3 parámetros, así que el techo llega rápido. Ampliar el banco es el siguiente trabajo, no un bug.

## 4. Cómo se ejecuta

```powershell
$py = "C:\Users\lefer\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"
cd "C:\Users\lefer\OneDrive\Documentos\GLOBALIA M2M\micelio"

& $py -m unittest discover -s tests                 # suite
& $py -m micelio.cli run --repo "./.runs/colonia" --cycles 5
& $py -m micelio.cli bench --workdir "./.runs/b" --generations 12 --evidence-dir "./.runs/evidence"
& $py -m micelio.cli status --repo "./.runs/colonia"
& $py -m micelio.providers --probe                  # qué IA hay disponible
```

Sin dependencias externas: solo biblioteca estándar de Python 3.10+.

## 5. Coste y red

- Proveedor por defecto: **determinista, 0 USD, sin red**.
- Ningún proveedor de red se usa sin `MICELIO_ALLOW_NETWORK=1` explícito.
- Las claves se leen de entorno (`MICELIO_OPENAI_KEY`) y no se escriben en el estado ni en logs.
- Probado: con red autorizada y **sin** Ollama corriendo, el ciclo degrada limpio en 8,7 s (no se cuelga).

## 6. Qué falta (siguiente trabajo, en orden)

1. **Ampliar el banco de tareas** de 4 a 12–16 con grader determinista y un conjunto *holdout* separado, para medir generalización y no solo ajuste.
2. **Conectar Ollama de verdad** cuando el usuario lo instale: el proveedor ya está escrito y probado; falta el modelo local descargado.
3. **Persistencia con historial** (append-only) en vez de reescritura completa de JSON, para que el estado sea auditable.
4. **Órganos funcionales**: hoy `tissue_builder` agrupa esporas por casta; falta que un tejido habilite una capacidad ejecutable (por ejemplo, un órgano de planificación que solo funcione con ≥3 esporas de la casta adecuada).
5. **Cierre del bucle de memoria**: las lecciones se guardan pero no condicionan la mutación de forma medible. Es la hipótesis del consejo que queda por probar.

## 7. Límites

- No se usó ningún modelo de pago ni se consumieron créditos.
- No se tocaron los repositorios públicos ni la rama `main` de nada.
- El código vive dentro de `GLOBALIA M2M\micelio\` y **no está versionado en su propio repositorio**: es el primer trabajo pendiente de higiene.
- La copia original en OneDrive (`ChatGPT\New project\micelio\runtime`) quedó **intacta** como evidencia.

---

# v4.1 — Integración de inteligencia externa real (8 dic 2026)

## CONSTRUIDO

| Módulo | Qué hace |
|---|---|
| `micelio/openrouter.py` | Cliente de OpenRouter: catálogo dinámico cacheado, filtro estricto de **precio 0**, rodeo entre modelos gratuitos, reintento en 429, registro del modelo que respondió, `health()` sin exponer la clave |
| `micelio/providers.py` (ampliado) | Cuarto proveedor `openrouter` en el registro; la cadena con red queda `[openrouter, deterministic]` y la de por defecto `[deterministic]` |
| `micelio/real_tasks.py` | Banco de 9 ítems con respuesta **calculada localmente** (aritmética, extracción JSON, clasificación por reglas) y grader determinista |
| `micelio/llm_evolution.py` | Bucle evolutivo con IA externa: genoma → estilo de prompt + temperatura + max_tokens → llamada real → grader → selección → mutación → descendencia, con caché y evidencia |
| `tests/test_real_tasks.py`, `tests/test_openrouter.py` | 16 pruebas nuevas sin red |

## FUNCIONANDO (ejecutado)

```
python -m micelio.openrouter --probe     -> ok, is_free_tier, limit 50, usage 0 (0 USD gastados)
python -m micelio.openrouter --catalog   -> 471 modelos, 13 gratuitos de texto, cacheado en data/
llamada real                              -> {"suma": 42, "capital_francia": "Paris"} en 22,4 s
cadena de proveedores                     -> default [deterministic] · con red [openrouter, deterministic]
evolución con IA externa (2 gen × 3)      -> un genoma logró score 1.000 (9/9 ítems) con
                                             nvidia/nemotron-3-ultra-550b-a55b:free
suite completa                            -> Ran 63 tests, OK
```

## REPARADO en esta iteración

1. **Defecto propio detectado al ejecutar:** la clave de caché solo incluía el prompt, así que genomas con distinta temperatura compartían la misma medición y la evolución era una ilusión. Ahora incluye temperatura y `max_tokens`.
2. **Confusión entre «fallo de proveedor» y «mala respuesta»:** antes un 429 contaba como fitness 0 y corrompía la selección. Ahora un fallo de proveedor deja `score = None` (`sin medir`) y no participa en la selección.
3. **Reintento ante límite de tasa:** se reintenta una vez por modelo ante 429 antes de pasar al siguiente.

## Límite externo real (no es un fallo de MICELIO)

Los modelos gratuitos de OpenRouter aplican **límites de tasa upstream**: en las últimas ejecuciones 7 de 9 llamadas devolvieron 429 del proveedor, no de nuestra cuota (la cuenta sigue en `usage: 0`, `limit_remaining: 50`). El sistema responde como se diseñó: registra `sin medir`, no inventa nota y sigue con el proveedor determinista. Para uso sostenido hace falta o bien esperar la ventana del proveedor, o bien un modelo local (Ollama), que ya está implementado y solo requiere instalación.

## SIGUIENTE AVANCE

Conectar `llm_evolution` al motor de colonia (`colony.py`) para que las esporas de un ciclo real usen la cadena de proveedores, y añadir el conjunto *holdout* (semilla distinta) como segundo criterio de selección.

