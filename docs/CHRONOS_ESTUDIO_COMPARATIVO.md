# CHRONOS — Estudio técnico comparativo previo

**Fecha:** 2026-12-09 · **Rama:** `habitat-v1` · **Estado:** investigación, no decisión de compra

**Objetivo:** no reinventar lo que ya funciona. Distinguir tres cosas y decidir solo sobre la tercera:

1. **Tecnología probada** en producción.
2. **Investigación experimental** con resultados medibles.
3. **Oportunidad propia de MICELIO**, donde lo anterior no llega.

Advertencia de método: ninguna tecnología entra por ser popular. Cada una se evalúa por el mecanismo concreto que resuelve, su licencia, su coste y lo que habría que renunciar para usarla.

---

## 0. Qué problema exacto debe resolver CHRONOS

Antes de comparar, el problema en términos operativos (lo que MICELIO necesita y lo que no):

| Necesidad de MICELIO | ¿Es orquestación convencional? |
|---|---|
| Una misión sobrevive a la caída del proceso y continúa exactamente donde estaba | Sí (ejecución durable) |
| Temporizadores y despertar sin mantener procesos vivos | Sí (alarmas/planificadores) |
| Misión padre espera a misiones hijas | Sí (workflows hijos / flows) |
| Idempotencia: la misma misión no se ejecuta dos veces | Sí (deduplicación por id) |
| Colonias que ofertan y negocian quién hace qué | **No** (protocolo de agentes) |
| Aprender a elegir colaborador según resultados pasados | **No** (asignación adaptativa) |
| Capacidades que se crean, recombinan y heredan | **No** (es de MICELIO) |
| La organización cambia sola (especialización, linajes) | **No** (ecología, no orquestación) |

Conclusión previa: **lo durable y lo programado se puede tomar prestado; la cooperación y la evolución no.**

---

## 1. Fichas técnicas

### A. Temporal — ejecución durable de referencia

**Mecanismo interno (probado en producción).** El flujo se escribe como código normal, pero el servidor guarda un **historial de eventos append-only** por ejecución. Al recuperarse, el worker **repite** el flujo desde el inicio: las decisiones se recalculan porque el historial es determinista, y las actividades no se reejecutan si ya quedaron registradas. Junto al historial hay una tabla de **estado mutable** de la ejecución. La única dependencia obligatoria del servidor es la base de datos de persistencia: Cassandra, PostgreSQL o MySQL; SQLite solo para desarrollo y pruebas, no producción. ([persistencia y bases soportadas](https://docs.temporal.io/temporal-service/persistence))

**Qué resuelve bien.** Recuperación exacta, temporizadores de meses, reintentos con backoff, *heartbeats*, misiones hijas, señales/consultas a flujos vivos, historial visible.

**Licencia.** Servidor **MIT** (verificado en [LICENSE](https://github.com/temporalio/temporal/blob/master/LICENSE)). Cloud es comercial.

**Coste.** Cloud: desde **50 USD por millón de acciones**, 0,042 USD/GB-h activo y 0,00105 USD/GB-h retenido; 150 USD de crédito inicial ([precios](https://temporal.io/pricing)). Autohospedado: coste de servidor + base de datos + workers.

**Infraestructura.** Servidor, base de datos, workers con SDK. Es una plataforma: pesa.

**Adaptación a MICELIO.** Alta en mecanismos, baja en producto. Nos interesa el **historial append-only + replay determinista**, no desplegar Temporal.

**Riesgo.** Complejidad operativa desproporcionada para un hábitat de colonias que hoy corre en Actions. El historial puede crecer sin límite si no se compacta.

---

### B. Restate — journal compacto y objetos con estado

**Mecanismo interno (probado, más joven).** Servidor en **un único binario Rust** con arquitectura de *stream processing*. Cada invocación tiene un **journal**: registra cada operación con efectos y su resultado; al fallar, se reproduce el journal, se saltan los pasos completados y continúa exactamente donde quedó. Introduce **objetos virtuales**: estado asociado a una clave con un único escritor a la vez, lo que evita carreras por diseño. Puede suspender funciones mientras esperan eventos, útil en FaaS. ([conceptos](https://docs.restate.dev/foundations/key-concepts))

**Licencia.** **Business Source License 1.1**, no es open source. Permite uso en producción propio, pero **prohíbe** operar una "Public Restate Platform Service" que deje a terceros registrar sus propios servicios; cambia a **Apache 2.0 a los 4 años** de cada versión (verificado en [LICENSE](https://github.com/restatedev/restate/blob/main/LICENSE)). Para MICELIO: uso interno sin problema; ofrecerlo como plataforma a terceros, problema legal.

**Coste.** Autohospedado = infraestructura propia. Cloud comercial (no evaluado).

**Adaptación a MICELIO.** Muy alta: **journal compacto por colonia** y **single-writer por colonia** son dos ideas que podemos implementar en stdlib, sin su servidor.

**Riesgo.** Licencia BSL si el producto se expone como servicio; madurez menor que Temporal.

---

### C. BullMQ — colas, planificadores y flujos

**Mecanismo interno (probado, ampliamente usado en Node).** Colas sobre **Redis** (y backend **PostgreSQL** disponible) con: Job Schedulers que generan trabajos periódicos (`upsertJobScheduler` con `every`), *Flows* con `FlowProducer` para árboles padre-hijos, deduplicación por identificador, retrasos, prioridades y reintentos. ([Job Schedulers](https://docs.bullmq.io/guide/job-schedulers), [Flows](https://docs.bullmq.io/guide/flows), [backend PostgreSQL](https://docs.bullmq.io/guide/postgresql))

**Licencia.** **MIT** (verificado en [LICENSE](https://github.com/taskforcesh/bullmq/blob/master/LICENSE)); existe una edición Pro comercial con funciones adicionales.

**Coste.** Autohospedado: Redis/PostgreSQL propio. Gestionado: coste del Redis gestionado.

**Adaptación a MICELIO.** Alta en ideas: **idempotencia por id de misión**, **árbol de misiones con dependencias**, **planificador por vencimiento**. Baja como dependencia: obligaría a Node + Redis, cuando el hábitat es Python stdlib.

**Riesgo.** Dependencia de infraestructura extra; atractivo si algún día hay muchos workers concurrentes.

---

### D. Erlang/OTP — organismos y supervisión

**Mecanismo interno (probado durante décadas).** Procesos ligeros aislados con buzón; **árboles de supervisión**: un supervisor arranca, para y monitoriza hijos, con estrategias de reinicio `one_for_one`, `one_for_all`, `rest_for_one`, límite de **intensidad y periodo** (máximo de reinicios por ventana) y políticas de apagado automático. Filosofía *let it crash*: el fallo se contiene y se reinicia. ([Supervisor Behaviour](https://www.erlang.org/doc/system/sup_princ.html))

**Licencia.** **Apache 2.0** (verificado en [LICENSE.txt](https://github.com/erlang/otp/blob/master/LICENSE.txt)).

**Adaptación a MICELIO.** Altísima como **patrón**: colonias como procesos supervisados, reinicio selectivo, límite de intensidad para no entrar en bucles de reinicio, aislamiento de fallos entre colonias. No adoptar BEAM: el hábitat es Python; el patrón se traslada.

**Riesgo.** Ninguno si se traslada el patrón; alto si se intenta portar el runtime.

---

### E. Contract Net Protocol — cooperación sin jefe

**Mecanismo (investigación clásica, probada en sistemas multiagente).** Un **gestor** anuncia una tarea; los **contratistas** evalúan su capacidad y presentan ofertas; el gestor adjudica al mejor; el contratista ejecuta y reporta. Variantes modernas: subastas, coste estimado, reputación, penalización por incumplimiento. Referencia clásica: Smith, *The Contract Net Protocol*, IEEE Transactions on Computers, 1980 ([DOI](https://doi.org/10.1109/TC.1980.1675516)); revisión reciente en robótica ([Springer](https://link.springer.com/article/10.1007/s43154-022-00087-4)).

**Licencia.** No hay software: es un protocolo. Sin coste ni dependencia.

**Adaptación a MICELIO.** Es la pieza que **no existe** en las tecnologías anteriores y la más alineada con la identidad del proyecto: el tablero ya publica ofertas; falta el ciclo completo anuncio → oferta con coste/capacidad → adjudicación → reporte → consecuencia.

**Riesgo.** Problemas conocidos: sobrecarga de mensajes, colusión, incumplimiento. Mitigable con histórico de resultados y límites.

---

### F. Adjacentes relevantes

**Cloudflare Durable Objects (probado).** Estado persistente por objeto y **alarmas** que programan la próxima activación; los objetos inactivos pueden hibernar. Workers Free: 100.000 peticiones/día y 13.000 GB-s/día; Paid: 1M peticiones/mes + 0,15 USD/M, 400.000 GB-s + 12,50 USD/M GB-s ([precios](https://developers.cloudflare.com/durable-objects/platform/pricing/)). Idea reutilizable: **un reloj por colonia, no un proceso por colonia**.

**Amazon EventBridge Scheduler (probado).** Programaciones únicas o recurrentes con reintentos y ventanas de entrega ([docs](https://aws.amazon.com/eventbridge/)). Idea reutilizable: evento que despierta a varias colonias interesadas; no requiere un orquestador central.

**Apache Airflow (probado).** DAG estáticos con dependencias y backfills. Limitación conceptual: el flujo se define por adelantado; MICELIO necesita **misiones que generan misiones**.

---

## 2. Matriz comparativa

| | Persistencia | Recuperación | Concurrencia | Cooperación | Licencia | Infra | Encaje MICELIO |
|---|---|---|---|---|---|---|---|
| **Temporal** | DB: Cassandra/PostgreSQL/MySQL (SQLite solo dev) | Exacta por replay de historial | Workers por cola de tareas | Workflows hijos | MIT (servidor) | Alta: servidor + DB + workers | Mecanismo alto / producto bajo |
| **Restate** | Journal por invocación + objetos con estado | Exacta por replay; single-writer por clave | Suspensión sin coste | Llamadas entre servicios | **BSL 1.1** (→ Apache 2.0 a 4 años) | Media: binario + servicios | **Muy alto** en ideas |
| **BullMQ** | Redis o PostgreSQL | Parcial (reintentos, stalled) | Workers concurrentes | Flows padre-hijo | MIT | Media: Redis/Postgres | Ideas alto / dependencia baja |
| **Erlang/OTP** | Estado en memoria + persistencia propia | Supervisión con reinicio | Procesos ligeros masivos | Buzones y monitorización | Apache 2.0 | Media: BEAM | **Patrón muy alto** |
| **Contract Net** | Según implementación | No es su función | Según implementación | **Núcleo del protocolo** | Sin licencia (protocolo) | Ninguna | **Oportunidad propia** |
| Durable Objects | Estado por objeto | Alarma + hibernación | Objetos aislados | Coordinación por objeto | Comercial (free tier) | Baja-media | Alta en "un reloj por colonia" |
| EventBridge | Servicio gestionado | Reintentos | Distribución de eventos | Eventos a varios destinos | Comercial | Baja | Media |

---

## 3. Respuestas a las cuatro preguntas

**1. ¿Cómo mantienen vivos sus procesos los sistemas duraderos?**
No los mantienen: los **reconstruyen**. Temporal y Restate guardan un historial/journal determinista y, tras una caída, **repiten** el flujo saltando los pasos ya completados. Erlang mantiene procesos vivos y delega la continuidad en el **supervisor** que reinicia. Son dos filosofías: *replay* (estado reconstruible) frente a *supervisión* (proceso reiniciable).

**2. ¿Cómo administran millones de tareas sin despertar a todos?**
Colas y **planificadores por vencimiento**: BullMQ genera el trabajo cuando toca (scheduler `every`), Durable Objects usa **alarmas** por objeto, EventBridge usa reglas y scheduler. El patrón común: **nada corre hasta que su plazo vence**, y el índice de "qué toca ahora" es una estructura de datos, no un proceso por tarea.

**3. ¿Cómo se organizan grupos sin un jefe que decida todo?**
Contract Net: **anuncio → oferta → adjudicación → reporte**. Cada agente estima su capacidad y coste; el anunciante elige. Se complementa con **estigmergia** (dejar resultados en el entorno para que otros los aprovechen) y con subastas/reputación. Es el patrón que MICELIO debe adoptar porque preserva diversidad y especialización.

**4. ¿Cómo aprenden a distribuir mejor el trabajo?**
Campo **experimental**, no probado a escala: aprendizaje por refuerzo multiagente, *bandits* para selección de colaboradores, optimización de asignación con costes. Aquí MICELIO puede aportar: ya tiene un registro de capacidades con utilidad medida; puede aprender **a quién delegar** usando resultados pasados (éxito, latencia, coste) en lugar de reglas fijas.

---

## 4. Qué reutilizar exactamente en MICELIO (y qué no)

### Reutilizar (mecanismos, no plataformas)

| Mecanismo | Origen | Dónde encaja en el hábitat actual |
|---|---|---|
| Historial de eventos append-only + replay determinista por misión | Temporal / Restate | `misiones.py`: hoy guarda estado final; falta el diario de pasos y la reanudación por replay |
| Single-writer por colonia (lease/owner) | Restate | `nucleo.py`: hoy dos publicadores pueden tocar la misma rama/estado; falta un dueño por colonia |
| Planificación por vencimiento (`next_due`) | Durable Objects / BullMQ | `misiones.py`: el planificador recorre todo; debe despertar solo lo vencido |
| Supervisión con límite de intensidad y estrategia de reinicio | Erlang/OTP | `supervisor.py`/`nucleo.py`: falta límite de reinicios por ventana y estrategia por tipo de colonia |
| Idempotencia por id de misión | BullMQ | `misiones.py`: evitar duplicados tras reintento |
| Ciclo Contract Net (anuncio/oferta/adjudicación/reporte) | Contract Net | `comunicacion.py` (tablero) + nuevo módulo de subasta |
| Reloj por colonia en vez de proceso permanente | Durable Objects | `nucleo.py`: alarmas persistidas por colonia |

### No adoptar (por ahora)

- **Temporal/Restate como plataforma:** servidor + base de datos + workers para un hábitat que vive en GitHub Actions; coste y complejidad desproporcionados. Restate añade riesgo de licencia BSL si se ofrece a terceros.
- **BullMQ como dependencia:** metería Node + Redis; sus ideas se copian en stdlib.
- **BEAM/Erlang:** se traslada el patrón de supervisión, no el runtime.
- **Airflow/DAG estático:** el flujo de MICELIO no se define por adelantado; las misiones generan misiones.
- **Cloudflare/AWS gestionados:** útiles para un segundo hábitat real, pero introducen proveedor y coste; primero el hábitat debe sobrevivir sin ellos.

---

## 5. CHRONOS v0 propuesto (mínimo, stdlib, sin nuevas dependencias)

Capa delgada sobre el hábitat actual, con seis mecanismos y un experimento comparativo:

1. **Diario por misión** (`misiones/<id>.jsonl`): pasos con entrada, salida y hash; reanudar = leer diario y saltar pasos completados.
2. **Dueño por colonia** (`owner.json` con pid, host, expiración): un solo escritor; lease renovable.
3. **Planificador por vencimiento**: índice `programadas.json` ordenado por `next_due`; el ciclo despierta solo lo vencido.
4. **Supervisión con intensidad**: máximo N reinicios por ventana; al superarlo, la colonia se marca como degradada, no se reintenta infinitamente.
5. **Idempotencia**: `id` de misión como clave; un reintento no duplica efectos.
6. **Subasta Contract Net**: anuncio con requisitos → ofertas con capacidad/coste estimado → adjudicación por utilidad medida → reporte al tablero.

**Experimento de validación (antes de adoptar nada más):**
- 2 versiones del planificador (actual vs v0) con las mismas misiones.
- Métricas: recuperación exacta tras corte (sí/no), duplicados (conteo), latencia de despertar (ms), número de operaciones de estado por ciclo, coste de almacenamiento, tasa de adjudicación exitosa en la subasta.
- Datos publicados en la rama `estado` para análisis externo.

**Criterio de aceptación:** CHRONOS v0 debe recuperar el 100% de misiones interrumpidas sin duplicados y despertar con menos operaciones que el planificador actual. Si no, no se adopta.

---

## 6. Riesgos y licencias (resumen legal práctico)

- **Temporal servidor: MIT** → uso y modificación libres; **Cloud de pago** por acciones y almacenamiento.
- **Restate: BSL 1.1** → producción propia permitida; **prohibido** operar plataforma pública con sus APIs; pasa a Apache 2.0 a los 4 años. Si MICELIO ofreciera el hábitat como servicio a terceros, Restate no es opción sin licencia comercial.
- **BullMQ: MIT**; la edición Pro es comercial.
- **Erlang/OTP: Apache 2.0** → sin problema si se portara.
- **Durable Objects / EventBridge:** servicios comerciales con niveles gratuitos limitados; riesgo de dependencia y de coste al crecer.
- **Contract Net:** protocolo público y papers citados; sin licencia que restrinja.

---

## 7. Conclusión

Lo que CHRONOS necesita **ya está resuelto en piezas**: historial + replay (Temporal/Restate), planificación por vencimiento (Durable Objects/BullMQ), supervisión con límite (Erlang/OTP). Lo que **no** está resuelto por ellos y es el corazón de MICELIO es el ciclo **anuncio → oferta → adjudicación → reporte → aprendizaje** entre colonias heterogéneas, y la evolución del propio repertorio.

Por eso la decisión recomendada no es adoptar una plataforma: es **implementar CHRONOS v0 como capa delgada** que copie los seis mecanismos probados y añada la subasta Contract Net, medida contra el planificador actual antes de conservarla.

## Fuentes

- Temporal: [persistencia](https://docs.temporal.io/temporal-service/persistence) · [precios](https://temporal.io/pricing) · [licencia MIT](https://github.com/temporalio/temporal/blob/master/LICENSE)
- Restate: [conceptos y journal](https://docs.restate.dev/foundations/key-concepts) · [licencia BSL 1.1](https://github.com/restatedev/restate/blob/main/LICENSE)
- BullMQ: [Job Schedulers](https://docs.bullmq.io/guide/job-schedulers) · [Flows](https://docs.bullmq.io/guide/flows) · [backend PostgreSQL](https://docs.bullmq.io/guide/postgresql) · [licencia MIT](https://github.com/taskforcesh/bullmq/blob/master/LICENSE)
- Erlang/OTP: [Supervisor Behaviour](https://www.erlang.org/doc/system/sup_princ.html) · [licencia Apache 2.0](https://github.com/erlang/otp/blob/master/LICENSE.txt)
- Contract Net: [Smith 1980 (DOI)](https://doi.org/10.1109/TC.1980.1675516) · [revisión Springer](https://link.springer.com/article/10.1007/s43154-022-00087-4) · [Wikipedia](https://en.wikipedia.org/wiki/Contract_Net_Protocol)
- Cloudflare Durable Objects: [precios](https://developers.cloudflare.com/durable-objects/platform/pricing/)
- Amazon EventBridge: [Scheduler](https://aws.amazon.com/eventbridge/)
- Apache Airflow: [documentación](https://airflow.apache.org/)
