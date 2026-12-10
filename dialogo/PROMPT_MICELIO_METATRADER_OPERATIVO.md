# PROMPT PARA DIXIE — MICELIO VISIBLE Y OPERATIVO EN METATRADER 5

## Misión principal

Quiero dejar de limitar MICELIO a experimentos aislados y empezar a verlo trabajar en un entorno de mercado observable.

El objetivo inmediato es que pueda abrir MetaTrader 5 y comprobar, en tiempo real, que MICELIO está conectado, recibe datos, procesa el mercado, genera decisiones, registra resultados y aprende de ellos.

**Prioridad absoluta: conseguir una primera versión funcional y visible cuanto antes.** No conviertas esta tarea en otra auditoría general, rediseño teórico ni campaña estadística interminable.

## Resultado que debe quedar construido

Una primera integración funcional de MICELIO con MetaTrader 5 en CUENTA DEMO, con estas capacidades:

1. Conectarse a una instancia MT5 disponible.
2. Leer y registrar ticks y/o velas de mercado con marca temporal, símbolo y fuente.
3. Mantener un flujo continuo de datos mientras el proceso esté activo.
4. Entregar esos datos a un agente de MICELIO que produzca decisiones explícitas: BUY, SELL o WAIT.
5. Registrar cada observación, decisión, razón, versión del agente y resultado posterior.
6. Mostrar en una interfaz o tablero sencillo que se actualice durante la ejecución:
   - estado de conexión MT5;
   - símbolos y última actualización recibida;
   - número de observaciones procesadas;
   - agentes realmente activos;
   - decisiones BUY/SELL/WAIT;
   - operaciones demo abiertas/cerradas, si se implementa ejecución;
   - P&L y métricas disponibles;
   - eventos, errores y trazabilidad de aprendizaje.
7. Permitir detener el proceso de forma segura y reanudarlo sin perder el historial.

## Punto de partida obligatorio

El contexto recibido indica que ya existen estos archivos:

- `micelio/market/mt5/contratos.py`
- `micelio/market/mt5/adaptador.py`
- `micelio/market/mt5/mock.py`
- `micelio/market/mt5/cli.py`

También se informó de una primera entrega y 11 pruebas aprobadas, pero el adaptador descrito era de solo lectura y anteriormente hubo un problema de comunicación IPC.

**No des por vigente ninguna de estas afirmaciones sin comprobar el repositorio.** Inspecciona la rama, el código, las pruebas, los commits y el entorno disponible. Reutiliza lo que funcione. No dupliques componentes ni sustituyas implementaciones válidas por una arquitectura nueva.

## Fases de ejecución — avanzar hasta donde el entorno permita

### Fase 1. Conexión y datos reales

- Comprueba si MT5 está instalado, abierto y accesible desde el entorno de ejecución.
- Comprueba la disponibilidad de la API/paquete Python y la comunicación IPC.
- Implementa o repara el adaptador real de solo lectura.
- Lee cuenta, servidor, símbolos y precios solo cuando la API lo permita.
- Recibe ticks/velas de forma continua y persístelos con timestamps y procedencia.
- Si MT5 no está disponible en el entorno de Dixie, no simules una conexión real: deja un diagnóstico concreto y prepara el comando/configuración mínima que el usuario deberá ejecutar en su PC Windows.
- Mantén un modo mock claramente separado del modo real.

### Fase 2. Agente que procesa el flujo

- Conecta el flujo de mercado a un agente existente de MICELIO.
- No inventes una población de esporas o colonias. Cuenta y muestra únicamente procesos/agentes que realmente estén ejecutándose.
- Cada agente debe tener identidad, versión, estado y registro de entradas/salidas.
- Como mínimo, un agente debe producir BUY, SELL o WAIT con una razón legible y datos que respalden su decisión.
- Registra también cuándo no hay señal. WAIT es una decisión válida, no un fallo.
- Si ya existe infraestructura de colonias/esporas reutilizable, intégrala y demuestra su actividad; si no, entrega primero un agente funcional y deja documentada la integración siguiente, sin fingir que el ecosistema ya existe.

### Fase 3. Tablero visible

Construye la visualización mínima que permita al usuario abrirla y ver MICELIO trabajando sin leer logs manualmente.

Debe mostrar estado vivo y diferenciar claramente:
- datos reales recibidos de MT5;
- datos mock/simulados;
- señales del agente;
- órdenes realmente enviadas;
- operaciones cerradas y resultados;
- aprendizajes confirmados frente a hipótesis.

Si el proyecto ya tiene dashboard, intégralo allí. No crees una aplicación paralela innecesaria. Si no existe un tablero reutilizable, crea la vista mínima y documenta cómo iniciarla.

### Fase 4. Ejecución de órdenes: solo demo y con barreras

La primera versión debe priorizar conexión, observación, señales y registro. La ejecución de órdenes puede implementarse si es viable, pero únicamente bajo estas condiciones:

- Cuenta DEMO confirmada por la API; si no puede confirmarse, bloquear envío de órdenes.
- Ninguna orden en cuenta real.
- Interruptor explícito de ejecución desactivado por defecto.
- Límites configurables de volumen, posiciones simultáneas y pérdida diaria.
- Validación de símbolo, volumen, stops y respuesta del servidor.
- Registro de solicitud, respuesta, ticket, precio y errores.
- Botón/comando de parada inmediata.
- No ocultar ni reintentar indefinidamente errores de ejecución.

Si la ejecución de órdenes no puede completarse con seguridad, no bloquees el resto: deja funcionando datos reales + señales + tablero y documenta el bloqueo exacto.

## Aprendizaje: qué significa y qué no significa

No declares que MICELIO está aprendiendo solo porque genera señales o acumula registros.

Para afirmar aprendizaje debe existir un mecanismo verificable:
- estado o parámetros del agente antes y después;
- experiencia utilizada para actualizarlo;
- criterio de actualización;
- evaluación antes/después en datos no usados para el ajuste;
- historial reproducible de cambios.

Empieza con el mecanismo de aprendizaje que ya exista y pueda probarse. No inventes aprendizaje autónomo ni atribuyas a una colonia cambios que no ocurrieron.

## Criterios de aceptación

La entrega mínima se considera útil cuando se puede demostrar:

1. MT5 real conectado o, si el entorno no permite conectarlo, diagnóstico exacto y procedimiento mínimo para conectar desde Windows.
2. Flujo de datos identificable y persistido.
3. Al menos un agente real de MICELIO procesando observaciones.
4. Señales BUY/SELL/WAIT registradas con timestamps y razones.
5. Tablero que permita observar el proceso en ejecución.
6. Pruebas automatizadas del adaptador, flujo, agente y persistencia.
7. Instrucciones cortas para iniciar, observar y detener MICELIO.
8. Separación inequívoca entre demo, real y mock.

## Reglas de trabajo

- Trabaja en la rama de diálogo indicada. No modifiques `main`.
- Parte del HEAD remoto actual y conserva los commits ajenos; integra los cambios sin sobrescribir trabajo reciente.
- Implementa y prueba. No respondas únicamente con un plan.
- No hagas otra auditoría general de GAME-001. Solo toca GAME-001 si es necesario para conectar un agente existente al flujo.
- No ejecutes otra campaña masiva de episodios como sustituto de la integración con MT5.
- No gastes tiempo en métricas o documentación que no habiliten el uso.
- Si aparece un bloqueo de entorno, termina primero todo lo que sí pueda construirse y deja el bloqueo concreto, su causa y el paso mínimo requerido al usuario.
- Nunca uses credenciales reales ni las escribas en el repositorio, logs o informes.
- No envíes órdenes a cuentas reales, bajo ninguna circunstancia.
- No afirmes que algo está conectado, ejecutándose, aprendiendo o publicando si no existe evidencia verificable.

## Publicación obligatoria

Publica código, pruebas, tablero e instrucciones en esta rama. Incluye un informe breve con:

- SHA inicial y final;
- qué funciona realmente;
- si hubo conexión MT5 real o solo mock;
- símbolos y datos recibidos, con volumen y periodo;
- cantidad de agentes/procesos realmente activos;
- señales generadas;
- si se enviaron órdenes demo o no;
- pruebas ejecutadas y estado del CI;
- cómo iniciar el sistema en Windows/MT5;
- bloqueos que requieran intervención del usuario.

**La meta no es otro documento que describa cómo podría funcionar MICELIO. La meta es que el usuario pueda abrir MetaTrader 5, iniciar MICELIO y verlo recibir datos y trabajar. Construye esa primera versión ahora.**
