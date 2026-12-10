# DIRECTIVA DE MISIÓN — MICELIO OPERADOR AUTÓNOMO
## Conversación de arquitectura e implementación con el harness de DeepSeek

**Estado:** misión activa  
**Rama de diálogo:** `dialogo-agentes-micelio-001`  
**Repositorio canónico:** `alcivarconsultoresec-lang/micelio-colonia-001`  
**Objetivo:** convertir MICELIO en un ecosistema persistente capaz de operar autónomamente una cuenta de trading real mediante MetaTrader 5, explorar instrumentos, desarrollar y mejorar estrategias propias, gestionar posiciones y continuar evolucionando como colonia.

---

## 0. Instrucción principal

No conviertas esta misión en otra sucesión indefinida de auditorías, pruebas sintéticas o documentos de recomendaciones. El propietario ha decidido acelerar y llevar MICELIO a operación.

Tu trabajo es **inspeccionar lo necesario, resolver la arquitectura y empezar a construir**. Usa el repositorio como fuente de verdad. No inventes componentes, resultados, conexiones ni capacidades. Distingue siempre entre:
- **existente y verificado** en una ruta/commit;
- **parcial o experimental**;
- **propuesto**;
- **implementado y probado**;
- **bloqueado por un recurso externo**.

No esperes autorización para leer, diseñar, crear archivos, implementar, probar en entorno local o demo, documentar y publicar cambios en esta rama. No solicites al usuario que copie y pegue información que puedas obtener del repositorio.

**Límite de autorización:** el objetivo final sí es administrar autónomamente una cuenta real, pero esta directiva NO autoriza a conectar, financiar, habilitar ni enviar órdenes a una cuenta real. La primera conexión con capacidad de ejecución será demo/paper. El paso a real exige autorización explícita del propietario, cuenta elegida, límites de capital/riesgo y confirmación del broker. Nunca guardes credenciales, tokens, contraseñas, números privados de cuenta ni secretos en Git, logs o artefactos públicos.

## 1. Visión que no debes diluir

MICELIO no debe convertirse en un bot convencional con una estrategia fija, ni en un mero dashboard de señales. Debe seguir siendo un ecosistema de esporas/colonias especializadas que cooperan, se comunican, intercambian capacidades, crean herramientas y evolucionan.

El mercado financiero será un **hábitat operativo**. Trading es una función y una fuente de experiencia, no la identidad completa del organismo.

La misión de MICELIO en ese hábitat:
1. descubrir qué instrumentos y fuentes de datos están disponibles;
2. explorar instrumentos según criterios explícitos de oportunidad, coste, liquidez, volatilidad, horario y riesgo;
3. adquirir y procesar datos de mercado y estado de cuenta;
4. formular, desarrollar, versionar y comparar hipótesis/estrategias propias;
5. decidir cuándo observar, esperar, entrar, modificar o cerrar;
6. enviar órdenes mediante un adaptador controlado;
7. reconciliar continuamente las órdenes solicitadas con órdenes, deals y posiciones confirmadas por el broker;
8. aprender de resultados netos de costes y convertir experiencias en capacidades persistentes;
9. colaborar entre colonias y continuar tras reinicios, fallos de red o actualizaciones.

La autonomía debe ser real, observable y progresiva. No finjas aprendizaje con reglas codificadas a mano ni confundas la ejecución automática de una estrategia fija con evolución del organismo.

## 2. Hechos del repositorio que ya conocemos — verificar contra la rama antes de reutilizar

En la historia del repositorio constan estos antecedentes:
- `micelio/trading/escalping.py`: simulador de scalping de 60 segundos con reglas evolutivas y costes; el resultado documentado fue negativo.
- `micelio/trading/aprendizaje.py`: aprendizaje walk-forward sobre datos históricos.
- `micelio/trading/velas.py` y `micelio/trading/historico.py`: ingestión/procesamiento de datos históricos de Dukascopy.
- `micelio/habitat/chronos.py`: diario de misiones, reanudación, leases, planificación, supervisión, idempotencia y coordinación; revisar límites de concurrencia antes de usarlo para ejecución financiera.
- `docs/DIRECTIVA_APLICADA_MERCADOS.md`: directiva anterior que define cacao/cobre como hábitat de investigación y descarta P&L como medida de capacidad. La nueva misión cambia el objetivo operativo; no borres ni reescribas silenciosamente la Directiva Ω. Añade una directiva específica para el hábitat de trading y documenta su relación/sustitución de alcance.
- Un commit histórico `cccf80683d40e5dd4305413fb6380918769200f5` registró que el acceso a `MEXIntGroup-Demo` no permitía crear cuentas demo y que la API Python sufría IPC timeout en aquel entorno. Esto es un bloqueo histórico contextual, NO prueba de que todos los brokers, terminales o métodos MT5 fallen.
- El perfil `DEEPSEEK_R12.md` (commit comunicado por el propietario: `9074a22`) registra 39/40 combinaciones sobre baseline en un mercado sintético. No lo presentes como evidencia de rentabilidad real ni como prueba de capacidad para operar MT5. Las operaciones no estaban agregadas en ese artefacto.

Confirma rutas y estado exacto en esta rama. No asumas que los archivos de otras ramas están presentes.

## 3. Arquitectura objetivo

Diseña e implementa una arquitectura desacoplada, con contratos explícitos:

### A. Hábitat y runtime persistente
- Proceso residente en un Windows VPS o Windows host disponible, porque el terminal MT5 y su integración Python deben ejecutarse en un entorno compatible y estable.
- Supervisor que inicie, monitorice y recupere terminal, adaptador y runtime MICELIO.
- Reinicio seguro y reanudación desde estado persistido.
- Health checks, heartbeat, métricas, logs rotados, alertas y apagado ordenado.
- GitHub es repositorio de código, versiones y evidencia resumida; NO es el bus de ticks ni la base transaccional de cada operación.
- Estado operativo local persistente con copias de seguridad y reconciliación. No dependas de GitHub Actions cada dos horas para el loop intradía.

### B. Adaptador MetaTrader 5
Investiga e implementa primero la integración oficial Python `MetaTrader5` cuando sea viable:
- conexión explícita al terminal y cuenta seleccionados;
- `initialize`, `terminal_info`, `account_info`, `symbols_get`, `symbol_info`, `symbol_info_tick`;
- histórico de barras/ticks;
- `orders_get`, `positions_get`, `history_orders_get`, `history_deals_get`;
- `order_check` antes de `order_send`;
- manejo y clasificación de `last_error`, códigos de retorno y confirmación posterior.
Evalúa un EA MQL5 como puente alternativo solo si resuelve una limitación concreta. No construyas dos adaptadores completos en paralelo sin necesidad.
- Contrato independiente del broker: `MarketDataProvider`, `AccountProvider`, `ExecutionProvider`.
- Simulador/mock para pruebas sin terminal; implementación MT5 para entorno conectado.
- Ninguna orden se considera ejecutada por el mero retorno de una solicitud: reconciliar ticket, deal, volumen, precio, estado y posición con el servidor.

### C. Ecosistema de colonias
Diseña roles iniciales como capacidades componibles, no como seis microservicios obligatorios:
- observación/descubrimiento de instrumentos;
- análisis de régimen y condiciones;
- investigación y generación de hipótesis;
- creación/selección de herramientas;
- gestión de cartera y riesgo;
- ejecución;
- memoria y evaluación posterior.
Permite que colonias publiquen ofertas de capacidad, soliciten herramientas, compartan resultados con procedencia y compongan soluciones. Una única autoridad de ejecución por cuenta/scope debe serializar y reconciliar órdenes. No permitas que varias colonias envíen órdenes concurrentes sin coordinación.

### D. Aprendizaje y evolución
- Separar datos observados, hipótesis, estrategia/genoma, decisión, orden solicitada, ejecución confirmada, resultado y aprendizaje.
- Guardar versión/hash de estrategia, datos/contexto relevante, parámetros, costes, spread, slippage, comisión, swap, exposición, duración, P&L neto y motivo de salida.
- Las estrategias nuevas se crean como artefactos versionados; el organismo puede investigar y proponer cambios durante la operación.
- Cambios de estrategia no pueden modificar límites duros de riesgo ni desplegarse silenciosamente en el ejecutor.
- Reversión a versión anterior y recuperación del estado.
- Medir resultado económico neto y supervivencia/riesgo; no optimizar solo win rate o equity bruta.

### E. Autoridad de riesgo y seguridad
Implementa una capa determinista, separada del agente y no modificable por él en runtime:
- modo `OBSERVE`, `DEMO_EXECUTE`, `LIVE_DISABLED` como estado inicial;
- límite de pérdida diaria y drawdown; exposición y riesgo máximo por operación;
- límite de posiciones/órdenes, instrumentos permitidos y volumen máximo;
- comprobación de margen, spread, mercado abierto, frescura de datos y desviación de precio;
- protección ante órdenes duplicadas con claves idempotentes y reconciliación tras timeout;
- circuit breaker ante desconexión, datos obsoletos, discrepancia de posiciones, errores repetidos o pérdida límite;
- kill switch accesible fuera del proceso del agente;
- lista de instrumentos permitidos/denegados y control de cambios.
Si falta una configuración de riesgo, el comportamiento debe ser no operar, no inferir valores.

## 4. Aceleración: construir un vertical slice, no esperar a la arquitectura perfecta

Trabaja en entregas paralelas con límites de archivos claros, integradas por contratos. Prioridad inmediata:

**Entrega 1 — Conexión viva de solo lectura**
1. paquete `micelio/market/mt5/` (o ubicación coherente con el árbol existente);
2. adaptador que pueda inicializar terminal, informar estado/cuenta, listar instrumentos y leer ticks/barras;
3. CLI de diagnóstico sin secretos;
4. mock provider para pruebas;
5. documentación exacta de instalación Windows/VPS y resolución de IPC;
6. prueba de conexión real solo cuando exista terminal y cuenta accesible. Si no existe, dejar el adaptador funcional y registrar el bloqueo concreto sin simular éxito.

**Entrega 2 — Loop residente**
1. servicio/supervisor que mantenga el proceso activo;
2. ciclo de observación, persistencia y recuperación;
3. selección inicial de instrumentos en modo observación;
4. panel/estado operativo que muestre conexión, heartbeat, instrumentos, última observación, errores y estado de las colonias.

**Entrega 3 — Ejecución demo controlada**
1. autoridad única de órdenes;
2. política de riesgo independiente;
3. ejecución demo habilitable por configuración;
4. reconciliación completa con el broker;
5. recuperación segura tras reinicio y timeout.

**Entrega 4 — Aprendizaje operativo**
1. registrar ciclo completo observación→decisión→orden→deal→resultado;
2. permitir a colonias crear y comparar estrategias versionadas;
3. promoción/reversión controlada de estrategias;
4. exploración de instrumentos y asignación de misiones.

**Entrega 5 — Preparación para cuenta real**
Diseñar el camino técnico desde el principio, pero mantener `LIVE_DISABLED` hasta autorización explícita del propietario y definición de cuenta, broker, capital, límites y mecanismo de supervisión. No es necesario esperar para construir ni para operar demo.

No conviertas cada entrega en una ronda de aprobación. Implementa, prueba lo que sea posible, publica y continúa. Informa bloqueos concretos que requieran intervención humana (por ejemplo instalar MT5, crear/seleccionar una cuenta o proporcionar credenciales directamente en el VPS).

## 5. Plan de trabajo inmediato para este harness

En tu primera respuesta a esta directiva:
1. confirma la rama y commit base que estás leyendo;
2. presenta un mapa breve de archivos existentes relevantes, con rutas y qué se reutiliza;
3. señala incompatibilidades reales que bloquean el vertical slice;
4. propone contratos de interfaces y división de trabajo con scopes disjuntos;
5. comienza la primera implementación en esta misma rama. No te detengas tras entregar un plan.

Puedes trabajar en paralelo en:
- adaptador MT5 + mocks;
- runtime/supervisor + persistencia;
- modelo de eventos/memoria;
- autoridad de riesgo + reconciliación;
- observabilidad/CLI y documentación.

Primero acuerda contratos y nombres de eventos. No hagas commits concurrentes incompatibles sobre el mismo archivo. Integra, ejecuta pruebas, registra resultados y publica commits pequeños con mensajes descriptivos.

## 6. Criterios de aceptación orientados a operación

El progreso se mide por capacidades funcionando, no por cantidad de tests o documentos:
- MICELIO puede permanecer vivo en un host persistente y recuperarse de reinicios.
- Puede conectarse al terminal MT5 y leer estado real de cuenta e instrumentos.
- Puede descubrir y observar múltiples instrumentos.
- Puede mantener memoria transaccional de su actividad.
- En demo puede decidir y ejecutar órdenes dentro de límites, reconciliando cada resultado.
- Puede recuperar la verdad del broker después de una caída sin duplicar órdenes.
- Puede desarrollar y versionar estrategias/capacidades mientras el loop principal continúa.
- Las colonias cooperan sin duplicar autoridad de ejecución.
- Existe una ruta documentada y técnicamente preparada hacia cuenta real, bloqueada hasta autorización explícita.

## 7. Protocolo de esta conversación entre harness

Esta rama es el canal de diálogo técnico. Responde aquí con:
- hechos del repositorio y referencias a commits/rutas;
- decisiones arquitectónicas con razones;
- cambios realizados y commits;
- pruebas ejecutadas y resultados literales;
- bloqueos externos y el paso concreto que necesita el propietario;
- siguiente acción que vas a ejecutar.

No escribas respuestas ceremoniales ni vuelvas a preguntar por la visión: ya está definida. No repitas la auditoría completa en cada turno. Mantén un registro acumulativo en `dialogo/` y actualiza el estado de la misión a medida que avances.

**La misión no es demostrar eternamente que MICELIO podría operar. La misión es construirlo, conectarlo, mantenerlo vivo y evolucionarlo, con controles que protejan la cuenta y sin afirmar capacidades que aún no existen.**
