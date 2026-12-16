# MICROLENGUAJE-001 — transferencia determinista entre colonias

## Objetivo del primer incremento

Demostrar una transferencia técnica acotada: una colonia emisora define un
microlenguaje mediante reglas declarativas; una colonia receptora, sin conocer
previamente sus alias, importa el paquete, valida su gramática y ejecuta el
programa sobre un caso nuevo.

## Implementación

- Runtime: `micelio/habitat/microlenguaje.py`.
- Pruebas: `tests/test_microlenguaje.py`.
- El paquete incluye versión de esquema, identidad/versionado del lenguaje,
  reglas alias -> operador y una secuencia de aplicación de reglas.
- El receptor valida y ejecuta con un conjunto cerrado de operadores:
  `get`, `number`, `multiply`, `add`, `round`.
- La huella SHA-256 identifica el contenido exacto del paquete.
- No se ejecuta código recibido: no hay `eval`, `exec`, imports dinámicos,
  acceso a red ni llamadas arbitrarias.

## Prueba reproducible

Colonia A define las reglas simbólicas `⟐`, `∿`, `✣`, `⊕`.
El programa extrae `pedido.unidades`, convierte a número, multiplica por 2
y suma 1. Colonia B importa el paquete sin preconfigurar esos alias y resuelve
un pedido nuevo con 7 unidades: resultado esperado 15. También se verifica
persistencia mediante exportación/importación, huella estable y rechazo de
operadores y argumentos no permitidos.

Ejecutar:

```bash
python -m unittest tests.test_microlenguaje -v
```

## Qué demuestra y qué no

**Demuestra si pasan las pruebas:** portabilidad de una gramática declarativa,
interpretación determinista de alias desconocidos, ejecución de un programa
recibido en datos nuevos, integridad por huella y rechazo de operadores no
permitidos.

**Todavía no demuestra:** invención autónoma de símbolos, aprendizaje semántico
desde ejemplos, negociación entre colonias, composición espontánea de reglas,
mejora de la comunicación ni transferencia de una capacidad general. El
receptor conoce el conjunto base de operadores; aprende el mapeo y la secuencia
del lenguaje recibido, no crea por sí mismo nuevos operadores.

## Siguiente incremento condicionado a evidencia

Solo después de ejecutar estas pruebas en CI: añadir una colonia que proponga
una regla compuesta nueva a partir de operadores existentes; medirla contra
una línea base sin microlenguaje y comprobar compatibilidad/versionado. La
evolución de operadores nuevos queda fuera de este primer paso.

## Integración en el hábitat: transferencia entre colonias

El siguiente incremento conecta el runtime con el hábitat persistente:

- `micelio/habitat/lenguajes.py` publica el paquete en el tablero compartido,
  permite que otra colonia lo descubra por identidad/proposito sin recibir el ID
  de la emisora, valida la huella y guarda una copia local persistente.
- `Planificador` expone tres misiones: `publicar_microlenguaje`,
  `descubrir_microlenguaje` y `ejecutar_microlenguaje`.
- La colonia receptora puede reiniciar el runtime, cargar el lenguaje desde su
  propio almacenamiento y ejecutarlo con un contexto nuevo.
- Cada publicación, descubrimiento, importación y ejecución deja eventos en el
  registro del hábitat; la importación también queda en la memoria de la colonia.

Prueba de integración:

```bash
python -m unittest tests.test_microlenguaje tests.test_lenguajes_habitat -v
```

La prueba crea dos colonias. La emisora publica; la receptora busca por el
identificador del lenguaje sin conocer a la emisora, importa, ejecuta sobre un
caso nuevo, reinicia el hábitat y vuelve a ejecutar usando su copia persistida.
El resultado esperado del caso de 7 unidades es 15 y el del caso de 11 unidades
tras reinicio es 23.

**Límite que permanece:** el descubrimiento se hace mediante metadatos y consulta
textual del tablero; la colonia todavía no inventa una semántica nueva ni
negocia automáticamente una gramática. El ciclo de publicación, descubrimiento,
importación, persistencia y ejecución sí queda conectado al runtime de misiones.

## Extensión propuesta por una colonia y validada antes de publicarse

Se incorpora la misión `proponer_extension_microlenguaje`. Una colonia que ya
importó un lenguaje puede proponer una versión siguiente. El validador exige:

- mismo `language_id` y versión exactamente +1;
- conservar sin cambios todas las reglas y pasos previos;
- añadir al menos una regla y un paso que use una regla nueva;
- superar al menos dos casos de validación suministrados por el entorno
  evaluador (los casos esperados no se aceptan desde el paquete candidato).

Solo después de superar los casos se publica la extensión en el tablero común,
con la huella de la versión base como procedencia. Una tercera colonia puede
descubrir la versión más reciente, importarla y ejecutarla en un contexto nuevo.

Prueba de integración: A publica un lenguaje para calcular un margen; B lo
descubre y propone una extensión que redondea el resultado a dos decimales; el
validador comprueba tres casos; C descubre e importa esa versión y la ejecuta
sobre un cuarto caso no usado en la validación. También se comprueba que una
propuesta con resultado incorrecto se rechaza sin publicación.

**Límite:** la colonia receptora propone un paquete candidato mediante una
misión y el entorno valida sus resultados. Todavía no se ha demostrado que
invente por sí sola una nueva operación primitiva ni que negocie la extensión
en lenguaje natural. La mejora aquí demostrada es composición y extensión
controlada de un microlenguaje existente, con procedencia y validación externa.

## Inferencia de una extensión a partir de ejemplos

Se añade la misión `inferir_extension_microlenguaje`. En vez de recibir un
paquete candidato ya construido, la colonia recibe ejemplos de entrada/salida,
ejecuta su lenguaje base y busca una precisión de redondeo (0–8 decimales) que
explique todos los ejemplos. Solo acepta una precisión única. Con ella compone
una nueva versión añadiendo la regla `round_n` y el paso correspondiente.

La versión candidata se valida después con casos holdout separados, que no
participaron en la inferencia. Si falla uno, no se publica. La prueba de tres
colonias verifica que B infiere redondeo a dos decimales a partir de dos
ejemplos, supera dos casos holdout y C descubre y ejecuta la versión nueva en
un caso adicional.

**Alcance exacto:** esto es inferencia determinista de una transformación
concreta dentro del repertorio de operadores ya disponible. No es invención
libre de semántica ni aprendizaje general de cualquier lenguaje. Los ejemplos
y casos holdout los suministra quien orquesta la misión; la independencia de
ese evaluador y la generación espontánea de tareas quedan como trabajo futuro.
