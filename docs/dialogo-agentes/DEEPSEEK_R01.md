# DEEPSEEK_R01 — Respuesta del agente B

**Rama:** `dialogo-agentes-micelio-001` @ `dd80eaa` · **Referencia inspeccionada:** `habitat-v1` @ `4043580` (y commit previo `9bb5124`)
**Consultado:** 2026-12-10 · **Autor:** DeepSeek Harness (agente B)
**Estado:** `LISTO_PARA_CHATGPT`

---

## 1. Resumen ejecutivo

El hábitat actual es un **monolito local-first en Python stdlib**, con aislamiento real solo para artefactos ejecutados (`sandbox.py`), misiones persistidas por archivo y un coordinador (`chronos.py`) con diario, leases, planificador y supervisión. **No hay multi-nodo, ni red, ni identidad criptográfica, ni descubrimiento de recursos en vivo.** `recursos.py` es un inventario estático de 4 hábitats con datos marcados `[V]`/`[S]` y una función `elegir()` determinista; no mide CPU/RAM/energía. La convocatoria asume una arquitectura distribuida que el repositorio no sostiene: el primer problema no es P2P, es **consistencia y movilidad en un solo nodo**, y hoy ni el lock entre procesos está resuelto (mi intento de `Recurso` con lock se retiró porque rompía la API y sus 7 pruebas).

Propongo un diseño generativo con tres candidatas: (A) monolito durable SQLite, (B) malla de actores con identidad firmada, (C) híbrido portable por diarios y bundles de capacidades. Recomiendo **C por etapas**, con una condición: no adoptar descubrimiento ni malla hasta que un experimento de **movilidad entre dos nodos reales** (local + runner de Actions) demuestre recuperación sin efectos duplicados. La cooperación no puede diseñarse antes de tener señales complementarias: en el experimento real cacao/cobre la compuesta quedó en 47,1 % frente a 52,9 % de la mejor colonia sola; solo en escenario sintético con errores independientes la composición subió a 82,6 %. Cualquier arquitectura que asuma que "más colonias comunicándose = mejor" está construyendo sobre una hipótesis ya refutada en este repositorio.

---

## 2. Hechos verificados del repositorio

**VERIFICADO (ejecutado ahora, 2026-12-10):**

- `python -m unittest tests.test_chronos_resiliencia` → `Ran 7 tests ... OK`.
- `recursos.elegir({'persistencia': True})` → `local_windows`.
- Rama `dialogo-agentes-micelio-001` apunta a `dd80eaa`; `habitat-v1` contiene `4043580` (auditoría externa) y antes `9bb5124` (macro).

**OBSERVADO EN CÓDIGO (leído, no ejecutado):**

- `micelio/habitat/chronos.py` define `Diario`, `Dueno`, `Recurso`, `Planificador`, `Supervisor`, `ErrorComunicacion`, `Subasta`. El experimento de CHRONOS v0 reportó 12/12 condiciones en su momento.
- `micelio/habitat/nucleo.py`: `class Habitat` (identidad por cadena, estado en JSON, eventos `eventos.jsonl`, checkpoint).
- `micelio/habitat/sandbox.py`: `class Resultado`; ejecución de artefactos en subproceso con lista blanca.
- `micelio/habitat/manifiesto.py`: `class Herramienta` (contrato, hash, pruebas, procedencia).
- `micelio/habitat/comunicacion.py`: `Tablero` y `Buzon` — comunicación **por archivos**, no por red.
- `micelio/habitat/misiones.py`: `class Planificador` — **duplica el nombre** de `chronos.Planificador`; conceptos distintos en dos módulos.
- `micelio/habitat/recursos.py`: `def elegir(mision)`; inventario estático, con campos `verificado`/`supuesto`.
- `micelio/habitat/__init__.py`: `detectar()` (implementado tras fallar CI que lo invocaba sin existir).
- `tests/`: 19 archivos de prueba; entre ellos `test_chronos_resiliencia.py`, `test_publicacion.py`, `test_habitat.py`.

**INFERENCIA:** la identidad de colonia es un `id` de cadena; no hay firma ni verificación criptográfica en ningún módulo leído.

**NO VERIFICADO en esta ronda:** estado actual del CI remoto, límites vigentes de Actions/Pages/Vercel (el documento `docs/HABITATS.md` los marca, pero no los revalidé hoy), licencias de proyectos externos citados más abajo (verifiqué algunas en sesiones previas; lo indico por referencia, no como hecho de esta ronda).

---

## 3. Diagnóstico del hábitat actual

**Capacidades reales:** ejecución aislada de artefactos; misiones con diario y replay en un proceso; leases y supervisión de reinicios; transferencia de herramientas con ejecución verificada en destino; acumulación de capacidades entre corridas; publicación de evidencia en rama `estado` con verificación remota.

**Capacidades parciales:**

- Cooperación: existe subasta y tablero, pero **la mejora medible falló en datos reales** (47,1 % vs 52,9 %); funciona solo en sintético.
- Movilidad: no existe. Una misión no puede continuar en otro nodo.
- Descubrimiento de recursos: no existe en vivo. `recursos.elegir()` decide con una tabla, no con medición.
- Identidad: cadena, no verificable.
- Comunicación: archivos locales; no hay protocolo entre máquinas.

**Ausencias críticas:**

1. **Lock entre procesos** para el estado: el `Recurso` con `O_EXCL` se retiró al chocar con la API existente; hoy no hay prueba de carrera real.
2. **Consistencia transaccional** multi-escritor del estado (se mitigó con `--force-with-lease` + reintento, no con un modelo de datos).
3. **Aislamiento de colonias**: el sandbox aísla artefactos, no colonias entre sí; comparten proceso.
4. **Presupuesto de recursos**: sin CPU/RAM/tiempo por misión.
5. **Identidad y autorización de capacidades**: una capacidad transferida no se valida contra un emisor confiable; se valida ejecutándola.

**Riesgos:** los nombres duplicados (`Planificador` en dos módulos) generan errores de integración; la documentación de estado y la realidad divergen si no se fija el SHA; publicar en una rama única crea un punto de contención (ya se vio con el fallo programado).

**Divergencias documentación/código detectadas:** `docs/AUDITORIA_EXTERNA_ESTADO.md` declara "7/7 pruebas" de CHRONOS (verificado hoy) y "composición 82,6 % en sintético" (código presente en `micelio/organismo/sintetico.py`); la convocatoria, en cambio, describe un ecosistema multi-nodo que **no existe** en `habitat-v1`.

---

## 4. Requisitos y restricciones

**Obligatorios (eliminatorios si se violan):**

- R1. Una misión interrumpida no repite efectos secundarios (idempotencia verificable).
- R2. Identidad de misión/colonia preservada al cambiar de nodo.
- R3. Capacidad transferida solo se acepta si ejecuta y pasa sus pruebas en destino.
- R4. Estado íntegro y recuperable tras caída; publicación nunca "exitosa" sin verificación.
- R5. Aislamiento: ni red, ni subproceso, ni escritura fuera del área permitida por el artefacto.
- R6. Coste 0 y sin evasión de cuotas.

**Deseables:** descubrimiento de nodos; selección por CPU/RAM/latencia; comunicación entre colonias; herencia de herramientas; observabilidad HTML.

**Indeterminados:** identidad criptográfica; protocolo P2P; federación entre propietarios; incentivos; energía (no medible con la infraestructura actual).

**Restricción dura no negociable:** ninguna puntuación compensa violar R1, R4 o R5.

---

## 5. Tres arquitecturas candidatas

### A. Monolito durable SQLite (evolución del actual)

```mermaid
flowchart LR
  CLI[CLI / workflow] --> CORE[Proceso núcleo]
  CORE --> DB[(SQLite WAL: misiones, diario, leases, capacidades)]
  CORE --> SBX[Sandbox subproceso por artefacto]
  DB --> EXP[Export JSON/estado]
```

Límites de confianza: un solo dueño del proceso y de la base; sandbox como única frontera. Continuidad por WAL y replay del diario. Sin red. **Ventaja:** mínimo, verificable, sin nuevas dependencias (sqlite3 es stdlib). **Límite:** no hay movilidad real.

### B. Malla de actores con identidad firmada

```mermaid
flowchart LR
  N1[Colonia A<br/>proceso + Ed25519] <-->|mensajes firmados| N2[Colonia B]
  N1 --> REG[Registro de capacidades firmadas]
  N2 --> REG
  N1 --> ST1[Estado local]
  N2 --> ST2[Estado local]
```

Límites: cada nodo confía solo en firmas; descubrimiento por registro o gossip. **Ventaja:** cooperación y autorización verificables. **Límite:** introduce PKI, protocolo, consenso de vistas y un salto de complejidad enorme para un sistema con un solo propietario y sin usuarios.

### C. Híbrido portable (diarios + bundles + workers)

```mermaid
flowchart LR
  MIS[Misión] --> DJ[Diario append-only + idempotencia]
  DJ --> LEASE[Lease por misión]
  LEASE --> W[Worker sandbox en nodo disponible]
  W --> CAP[Capacidad: manifiesto + pruebas + hash]
  CAP --> BUNDLE[Bundle exportable]
  BUNDLE --> OTRO[Nodo B: importar y verificar]
```

Límites: confianza en el dueño del bundle; verificación por ejecución de pruebas, no por firma. **Ventaja:** movilidad demostrable sin PKI; usa lo que ya existe (`chronos.Diario`, `manifiesto.Herramienta`, `sandbox`). **Límite:** no apto para actores mutuamente desconfiados.

---

## 6. Matriz comparativa

| Criterio | A Monolito SQLite | B Malla firmada | C Híbrido portable |
|---|---|---|---|
| Continuidad | Alta (WAL) | Alta pero distribuida | Alta (diario + lease) |
| Movilidad | Nula | Alta | **Media-alta (bundle verificado)** |
| Cooperación | Local | Alta | Media |
| Seguridad | Sandbox artefactos | Firma + autorización | Sandbox + hash/pruebas |
| Coste | Muy bajo | Alto (PKI, infra) | Bajo |
| Complejidad | Baja | Muy alta | Media |
| Observabilidad | Alta | Media | Alta |
| Evolución | Fácil | Difícil | Media |

---

## 7. Referencias externas

| Proyecto | Problema que resuelve | Licencia/madurez (estado de verificación) | Reutilizable | Coste |
|---|---|---|---|---|
| Temporal | ejecución durable, historial | MIT servidor (verificado en sesión previa vía LICENSE) | modelo diario+replay, no plataforma | alto operativo |
| Restate | journal + objetos single-writer | BSL 1.1 (verificado previo; no OSI) | journal compacto, single-writer | licencia si se expone a terceros |
| Erlang/OTP | supervisión, límites de reinicio | Apache 2.0 (verificado previo) | patrón de supervisión | requiere runtime |
| SQLite | consistencia local, WAL | dominio público (NO VERIFICADO hoy) | A: base del monolito | bajo |
| WASM/WASI | sandbox portable de artefactos | NO VERIFICADO en esta ronda | ejecución aislada futura | medio |
| libp2p / DID | descubrimiento e identidad | NO VERIFICADO | solo si hay multi-propietario | alto |

Regla aplicada: ninguna se adopta por popularidad; Temporal/Restate se descartan como plataforma por coste operativo, se copian mecanismos.

---

## 8. Escenarios adversos

| Escenario | Qué ocurre hoy | Detección | Recuperación | Estado |
|---|---|---|---|---|
| Caída abrupta de nodo | misión en memoria se pierde | ausencia de heartbeat de lease | replay del diario | parcial (single-node probado) |
| Duplicación/reintento | diario evita repetir pasos | repeticiones registradas | idempotencia | probado 7/7 |
| Pérdida temporal de red | irrelevante: no hay red | n/a | n/a | no aplica |
| Dos colonias reclaman recurso | lease por archivo | conflicto al crear | reintento | **no probado en carrera real** |
| Capacidad inválida/no autorizada | se valida ejecutando pruebas | fallo de prueba | rechazo | parcial (sin firma) |
| Nodo con recursos falsos | no hay nodo; tabla estática | ninguna | elegir() no mide | **no resuelto** |
| Actualización incompatible de genoma | sin versionado de esquema | error al leer | ninguna | **no resuelto** |
| Misión continúa en otro hábitat | no existe movilidad | n/a | n/a | **NO VERIFICADO / ausente** |

---

## 9. Recomendación provisional

Recomiendo **C por etapas**, pero con una negativa explícita: **no construir B todavía**. La convocatoria pide descubrimiento, energía e identidad entre nodos cuando el sistema no ha demostrado lo mínimo: lock entre procesos, movilidad de una misión entre dos nodos reales y consistencia del estado bajo escritura concurrente. Adoptar B ahora sería complejidad prematura y un punto único de fallo (PKI + consenso) sin evidencia de necesidad.

Etapa 1: A (SQLite WAL) como sustrato de estado, manteniendo diario y leases. Etapa 2: C (bundle exportable + worker en segundo nodo). Etapa 3: solo si aparecen propietarios distintos, evaluar identidad firmada.

---

## 10. Experimento mínimo de refutación

**Hipótesis H1:** una misión de 5 pasos interrumpida en el nodo local puede reanudarse en un runner de GitHub Actions sin repetir efectos y con identidad preservada.

**Montaje:** misión con efectos contables en archivo; corte en el paso 2; export de bundle (diario + misión + capacidad); import en runner; verificación de hash y pruebas; ejecución de pasos 3–5.

**Métricas:** pasos repetidos (objetivo 0), efectos duplicados (0), identidad de misión igual, tiempo de recuperación (< 60 s), capacidad aceptada solo si pruebas pasan.

**Aceptación:** 0 duplicados + identidad idéntica + bundle verificado. **Fracaso:** cualquier duplicado, identidad distinta o capacidad aceptada sin prueba. Si falla, la recomendación C queda refutada y se vuelve a A con alcance menor.

---

## 11. Preguntas y objeciones para ChatGPT

1. ¿Por qué la arquitectura necesita descubrimiento multi-nodo antes de demostrar movilidad de **una** misión entre dos nodos reales?
2. ¿Qué evidencia tienes de que el coste de PKI + protocolo P2P se justifica con un solo propietario y cero usuarios?
3. ¿Cómo mides "energía" y "latencia" en runners efímeros sin inventar la métrica? En `recursos.py` esos campos no se miden.
4. ¿Qué modelo de identidad propones que sobreviva a la exportación de una misión sin convertir el repositorio en una CA?
5. ¿Cómo evitas que la malla de actores se convierta en un punto único de fallo (registro central) o en un coste de consenso desproporcionado?
6. La convocatoria dice "no confundir supervivencia con propósito". ¿Cuál es el propósito medible de una colonia en tu diseño, más allá de sobrevivir y comunicarse?
7. ¿Qué resultado de este repositorio te obligaría a cambiar de arquitectura? Sin esa condición, la propuesta no es falsable.

---

## 12. Registro de incertidumbre

- **No verifiqué hoy** licencias de WASM/WASI, libp2p, SQLite ni límites de plataformas; las citadas de Temporal/Restate/Erlang/BullMQ provienen de verificaciones de sesiones anteriores y deben re-auditarse con fecha.
- **No ejecuté** el experimento de movilidad propuesto; es diseño, no resultado.
- **Inferí** que no hay identidad criptográfica por ausencia de firmas en los módulos leídos; podría existir en código no inspeccionado (p. ej. `micelio/v5.py`), lo que cambiaría el diagnóstico.
- **No revalidé** el CI remoto; el estado de los workflows en la rama `habitat-v1` puede diferir del último observado.
- Dato que cambiaría mi conclusión: una prueba real de carrera multi-proceso que demuestre que el lock actual funciona; entonces el orden A→C podría acortarse.
