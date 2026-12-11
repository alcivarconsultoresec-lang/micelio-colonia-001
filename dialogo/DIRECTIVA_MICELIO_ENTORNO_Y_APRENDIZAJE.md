# DIRECTIVA PARA DIXIE — MICELIO DEBE HABITAR UN ENTORNO Y APRENDER

## Corrección de rumbo: leer antes de actuar

Esta directiva corrige explícitamente el enfoque de la tarea anterior.

**MICELIO NO ES UN BOT DE TRADING. NO ES UN GENERADOR DE SEÑALES. NO ES UN SISTEMA cuyo objetivo sea predecir EURUSD.**

MetaTrader era solamente una posible puerta de entrada a un entorno observable. Si MT5 no funciona, eso no justifica detener el trabajo ni reducir MICELIO a un bot que analiza ticks.

El objetivo real es construir y poner en marcha un sistema de vida artificial/aprendizaje autónomo que:

- se conecte a un entorno externo;
- perciba su estado y sus cambios;
- actúe dentro de ese entorno;
- reciba consecuencias y experiencia;
- aprenda y modifique su comportamiento;
- genere y conserve capacidades;
- permita observar todo en una dashboard;
- evolucione hacia múltiples esporas y colonias especializadas que cooperen y compartan capacidades.

La prioridad es **ver MICELIO habitando un entorno, actuando y aprendiendo**, no producir más reportes sobre por qué una integración concreta no fue posible.

## Objetivo de la entrega

Entregar una primera instancia viva y observable de MICELIO en un entorno que pueda ejecutarse de manera fiable en la infraestructura disponible.

El entorno puede ser:
- MetaTrader 5, si la conexión funciona;
- otro simulador de mercado o trading con API accesible;
- un entorno de simulación de agentes/robots;
- un videojuego o entorno interactivo programable;
- un entorno propio pequeño que MICELIO pueda percibir y modificar;
- otro proyecto open source apropiado que se pueda integrar y ejecutar.

**No te limites a estas opciones. Investiga alternativas concretas y elige la ruta más rápida que permita demostrar aprendizaje real.** No elijas un entorno solo porque sea fácil: debe ofrecer observaciones, acciones, consecuencias y una forma medible de mejorar.

## Autonomía técnica obligatoria

Si MetaTrader no está disponible o su IPC falla:

1. Registra el fallo exacto una sola vez.
2. Busca alternativas existentes: APIs, simuladores, entornos open source, proyectos GitHub y adaptadores reutilizables.
3. Compara brevemente las opciones por tiempo de puesta en marcha, facilidad de integración, capacidad de interacción y posibilidad de medir aprendizaje.
4. Selecciona una alternativa y constrúyela/integrala inmediatamente.
5. No esperes una nueva autorización del usuario para cambiar de herramienta o entorno.
6. No detengas el trabajo después de entregar un diagnóstico.

Si no existe una alternativa adecuada, construye un entorno mínimo propio con ciclo percepción → decisión → acción → consecuencia → aprendizaje. Debe ser ejecutable y observable, no solo una especificación.

## Qué debe existir en MICELIO

### A. Espora ejecutable

Al menos una espora real del sistema debe tener:
- identidad persistente;
- estado interno y memoria de experiencia;
- ciclo autónomo de percepción, decisión y acción;
- objetivo o misión explícita;
- capacidad de evaluar consecuencias;
- mecanismo de actualización/aprendizaje verificable;
- historial de generaciones/versiones o cambios.

No llames “espora” a un proceso que solo ejecuta una regla fija y no tiene ciclo de experiencia y adaptación.

### B. Entorno

El entorno debe ofrecer:
- estado observable y datos de entrada;
- acciones que la espora pueda ejecutar;
- consecuencias medibles de esas acciones;
- continuidad entre ciclos;
- interfaz/API o adaptador documentado;
- modo reproducible para probar y depurar.

No uses únicamente archivos históricos como si fueran un entorno interactivo. Los datos históricos pueden complementar el entorno, pero el objetivo es que MICELIO interactúe y reciba consecuencias.

### C. Aprendizaje demostrado

Implementa un experimento antes/después que demuestre adaptación:
- registra el comportamiento inicial;
- permite que la espora acumule experiencia;
- actualiza parámetros, política, memoria operativa o capacidades mediante un mecanismo explícito;
- evalúa de nuevo en condiciones comparables, incluyendo casos no vistos;
- compara con una espora/control sin aprendizaje;
- conserva evidencia reproducible.

No declares aprendizaje por el mero hecho de generar datos, ejecutar muchos episodios o cambiar parámetros sin demostrar mejora.

### D. Dashboard de MICELIO

La dashboard debe ser la ventana principal para observar el sistema. Debe mostrar datos vivos del proceso, no tarjetas decorativas ni cifras inventadas:

- entorno conectado y estado;
- esporas activas y sus identidades;
- colonias activas, si realmente existen;
- ciclos de percepción/acción;
- acciones realizadas y consecuencias;
- estado de aprendizaje y cambios confirmados;
- capacidades adquiridas y cómo se validaron;
- memoria/linaje e historial de generaciones;
- errores, recursos y actividad reciente.

La dashboard debe actualizarse mientras MICELIO funciona. Incluye instrucciones claras para iniciarla y detenerla.

### E. Camino hacia colonias cooperativas

No simules una población grande para aparentar progreso. Primero entrega una espora funcional. Después, si la infraestructura existente lo permite sin retrasar la primera demostración, incorpora al menos dos esporas con especializaciones distintas y un mecanismo observable de comunicación o transferencia de capacidades.

La arquitectura debe permitir crecer hacia:
- esporas especializadas;
- colonias;
- coordinación y división del trabajo;
- intercambio y validación de capacidades;
- creación y reutilización de herramientas;
- evolución colectiva.

## Proceso de trabajo

1. Inspecciona el HEAD remoto y la rama de diálogo. Lee el código existente, especialmente la dashboard, runtime, esporas, colonias, aprendizaje y adaptadores de entorno.
2. Identifica qué componentes existentes funcionan realmente. Reutilízalos.
3. Identifica el bloqueo concreto de MT5, sin dejar que domine el proyecto.
4. Busca alternativas y selecciona una con criterio práctico.
5. Implementa el entorno/adaptador y el ciclo de vida/aprendizaje que falte.
6. Arranca MICELIO y la dashboard. Ejecuta una demostración real.
7. Mide aprendizaje contra un control y conserva los datos.
8. Corrige los fallos que impidan observar o aprender y vuelve a ejecutar.
9. Publica código, pruebas, datos de demostración e instrucciones en esta rama.

No conviertas el paso 1 en una auditoría interminable. Inspecciona lo necesario para actuar.

## Restricciones importantes

- No modifiques `main`.
- Trabaja sobre el HEAD remoto actual de la rama de diálogo y conserva commits existentes.
- No inventes esporas, colonias, aprendizaje, actividad ni conexiones.
- Distingue claramente entorno real, simulador y mock.
- No hagas trading real ni envíes órdenes a cuentas reales.
- No conviertas la misión en un bot de trading ni en un optimizador de señales.
- No repitas campañas masivas de GAME-001 salvo que sean necesarias para una capacidad concreta de MICELIO.
- No respondas solo con planes, análisis o informes. Debes implementar y ejecutar.
- Si una vía falla, cambia de vía y continúa.
- No pidas al usuario que elija entre alternativas técnicas que puedes evaluar tú mismo.
- Si necesitas una acción física o credencial local que solo el usuario puede proporcionar, termina primero todo el trabajo independiente y solicita únicamente ese paso concreto.

## Definición de éxito

La entrega no se considera terminada por tener un adaptador, tests o un informe.

Debe poder demostrarse:

1. MICELIO inicia y se conecta a un entorno funcional.
2. Una espora identificable percibe el entorno y ejecuta acciones.
3. Las acciones tienen consecuencias observables.
4. La espora acumula experiencia y modifica su comportamiento.
5. La mejora se compara contra un control sin aprendizaje y se evalúa en condiciones no vistas.
6. La dashboard muestra el proceso en vivo y los datos reales generados.
7. El usuario dispone de instrucciones cortas para ejecutar la demostración en su equipo.

Si no puedes cumplir un punto por una limitación concreta, no abandones los demás.

## Publicación y respuesta final

Publica los cambios en la rama de diálogo. Entrega:
- SHA inicial y final;
- entorno elegido y motivo;
- comandos para iniciar MICELIO y abrir la dashboard;
- número real de esporas/colonias activas;
- acciones y ciclos realmente ejecutados;
- evidencia antes/después de aprendizaje frente al control;
- ubicación de los datos persistidos;
- limitaciones exactas que todavía requieran intervención del usuario.

**La orden central es sencilla: deja de intentar convertir MICELIO en un bot. Construye un organismo de software que pueda habitar un entorno, experimentar, aprender y mostrarme que lo está haciendo. Si una puerta se cierra, encuentra otra.**
