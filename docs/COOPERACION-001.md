# COOPERACIÓN-001 — ciclo de cinco saltos entre colonias

## Propósito

Conectar el aprendizaje y las capacidades transferibles con el hábitat compartido. Las colonias no se emparejan por identificadores fijos: una colonia expone una necesidad y las demás pueden descubrirla, responder y someter su capacidad a validación.

## Los cinco saltos implementados

1. **Detección de necesidad.** La misión `detectar_necesidad_capacidad` acepta evidencia de evaluación. Si no recibe una capacidad explícita, identifica la evaluación con mayor déficit frente al objetivo y deriva la necesidad desde su campo `capacidad` o `tarea`. Publica la solicitud en el tablero común y la guarda en memoria.
2. **Descubrimiento dinámico.** `descubrir_necesidades` consulta solicitudes abiertas de otras colonias y filtra por especialidades compartidas. La colonia receptora no necesita conocer de antemano la identidad de quien solicita.
3. **Oferta de capacidad.** `ofrecer_capacidad` permite responder a una solicitud con una herramienta registrada. Comprueba que la herramienta existe en el inventario local de la oferente, pasa sus propias pruebas y declara etiquetas/tipo compatibles con la necesidad. Una colonia no puede ofertar una herramienta ajena solo porque esté registrada globalmente.
4. **Validación y transferencia.** `evaluar_transferencia_cooperativa` recalcula el hash del contenido actual (no confía solo en el hash declarado), comprueba procedencia, ejecuta al menos dos casos holdout suministrados por el evaluador y solo instala la herramienta si todos pasan y la verificación de instalación también resulta correcta. Una solicitud resuelta deja de aparecer como abierta.
5. **Ejecución y feedback.** `ejecutar_feedback_capacidad` ejecuta la capacidad desde el entorno de la colonia receptora, registra salida, coste temporal, éxito/error y esperado, publica feedback y lo añade a la memoria de la colonia.

## Misiones persistentes

Las cinco operaciones están conectadas al `Planificador`, por lo que se encolan, persisten, ejecutan y registran como eventos del hábitat:

- `detectar_necesidad_capacidad`
- `descubrir_necesidades`
- `ofrecer_capacidad`
- `evaluar_transferencia_cooperativa`
- `ejecutar_feedback_capacidad`

## Prueba de integración

`tests/test_cooperacion.py` cubre:
- ciclo completo solicitante → descubrimiento → oferta → holdout → transferencia → feedback;
- inferencia de la necesidad a partir del mayor déficit de evaluación;
- rechazo de transferencia cuando falla un caso holdout;
- exclusión de solicitudes propias;
- cierre de solicitudes resueltas para evitar ofertas repetidas.

Ejecutar:

```bash
python -m unittest tests.test_cooperacion -v
```

## Qué queda demostrado y qué no

**Demostrable cuando pasa CI:** las colonias pueden publicar necesidades respaldadas por resultados, descubrir solicitudes compatibles de otras colonias, ofrecer herramientas registradas, validar transferencias con holdout independiente del paquete y conservar feedback.

**Todavía no demostrado:** que la colonia genere por sí misma todos los casos holdout; que entienda solicitudes en lenguaje natural; que descubra semánticas nuevas sin etiquetas/tipos compartidos; que el bucle principal de colonización invoque espontáneamente estas cinco misiones en cada generación; o que la cooperación aumente la aptitud evolutiva en un experimento poblacional controlado. El siguiente retorno al núcleo MICELIO debe conectar este protocolo con la selección de tareas y medir el efecto en generaciones reales, comparándolo contra una población sin cooperación.

## Límites de seguridad

Las herramientas siguen ejecutándose mediante el sandbox existente. No se ejecuta código recibido desde el tablero: se transfiere un artefacto ya registrado, se verifica su hash y se ejecutan pruebas y holdout antes de instalarlo. El tablero es persistente local al hábitat; su publicación entre runners separados requiere el mecanismo de sincronización del entorno.
