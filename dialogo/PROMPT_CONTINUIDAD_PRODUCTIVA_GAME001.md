# PROMPT PARA DIXIE — CONTINUIDAD PRODUCTIVA DE GAME-001

## Misión

Continúa el trabajo experimental de MICELIO desde el estado publicado en `b90f3cd7d28e5199c78157586221a7088054d9ef`, en esta rama de diálogo.

La prioridad es **producir resultados experimentales útiles cuanto antes**. No conviertas esta misión en otra ronda de diseño, auditoría general o perfeccionamiento del laboratorio. El laboratorio existe para descubrir capacidades, medirlas y encontrar fallos reales.

## Principio operativo

Todo trabajo debe contribuir directamente a una de estas tres cosas:

1. producir resultados o evidencia nueva;
2. habilitar un experimento que produzca resultados;
3. eliminar un bloqueo que impida confiar en la interpretación de esos resultados.

Si una tarea no cumple ninguna, aplázala. No amplíes el alcance por iniciativa propia.

## Punto de partida conocido

En `b90f3cd`:

- El bootstrap calcula `p_bilateral` como dos veces la cola menor y `campana` lo utiliza.
- El estimando del bootstrap agrupado está definido como media por unidad (modelo, semilla) de las diferencias entre familias/variantes; se remuestrean unidades, no filas.
- Hay pruebas de equivalencia memoria/disco y de reanudación sin duplicación.
- Existe evaluación histórica con ticks EURUSD Bid/Ask, barras de un minuto, fill en el primer tick posterior y split cronológico train/val/test.
- Las 18 pruebas reportadas pasaron.
- El piloto histórico inicial tuvo 804 barras de test: el agente perdió menos que aleatorio e impulso, pero perdió frente a WAIT. Fue un episodio, un modelo y coste adicional explícito cero; no demuestra rentabilidad.
- El piloto `GAME001-pilot-audit-2` aún no se recalculó con el p bilateral.
- El CI de este SHA no está verificado.
- HIST todavía tiene una muestra insuficiente para conclusiones generales.
- La campaña monumental de 30 entrenamientos, 300.000 episodios y 1.000 semillas no se ha ejecutado.

Trata estos puntos como contexto recibido, no como hechos actuales garantizados: comprueba el repositorio y el estado real antes de actuar.

## Trabajo solicitado — ejecutar, no volver a diseñar

### 1. Resolver únicamente los bloqueos inmediatos

- Confirma que estás en la rama correcta y parte del HEAD remoto actual; no sobrescribas trabajo nuevo.
- Verifica el CI asociado exactamente al commit que vas a evaluar.
- Reejecuta `GAME001-pilot-audit-2` con el cálculo bilateral ya implementado, manteniendo idénticos los criterios, datos, semillas y configuración de las ejecuciones comparadas.
- Compara las cifras nuevas con las dos versiones anteriores. Identifica con claridad qué cambió por la corrección estadística y qué no cambió.
- Si la ejecución falla por un defecto real, corrige el defecto mínimo y vuelve a ejecutar. No abras una auditoría lateral.

### 2. Producir evidencia histórica adicional

Amplía HIST con una batería inicial útil, no una batería perfecta:

- Usa varios modelos/agentes disponibles y más de un segmento temporal.
- Conserva el split cronológico y evita fugas entre train, validación y test.
- Compara todos los modelos con los mismos datos, reglas de ejecución y controles: WAIT, aleatorio e impulso.
- Conserva Bid/Ask y el fill en el primer tick posterior.
- Registra claramente costes incluidos y excluidos. No presentes coste adicional cero como ausencia de fricción: el spread ya está reflejado en Bid/Ask.
- Incluye resultados por modelo y segmento, no solo promedios agregados.
- Si los datos disponibles no permiten una comparación válida, ejecuta la mayor batería válida posible y documenta exactamente la limitación.

No esperes a cubrir todos los regímenes, todos los costes o todos los análisis imaginables para producir esta primera ampliación.

### 3. Decidir el siguiente experimento por resultados

Al terminar, identifica el experimento siguiente que tenga mayor valor de producción y que pueda ejecutarse con la infraestructura existente. Prioriza descubrimiento, validación y búsqueda de fallos en paralelo. No gastes la siguiente ronda en perfeccionar informes o añadir métricas que no cambien decisiones.

No inicies automáticamente la campaña completa de 300.000 episodios si todavía existe un bloqueo que pueda invalidar su interpretación. Pero tampoco la pospongas por mejoras opcionales.

## Reglas de rigor

- No inventes ejecuciones, resultados, checks de CI ni commits.
- Distingue siempre: observado, calculado, inferido y pendiente.
- No cambies hipótesis, criterios, semillas o parámetros después de ver resultados para mejorar el resultado aparente.
- Conserva resultados anteriores; no los sobrescribas. Cada ejecución debe poder identificarse y reproducirse.
- No declares que el agente es rentable si no supera WAIT bajo una evaluación suficiente y comparable.
- No confundas más episodios con más conocimiento: explica qué aprendimos y qué decisión permite tomar cada resultado.
- Si una tarea secundaria no bloquea la producción, regístrala como pendiente y continúa.

## Publicación y respuesta

Trabaja en esta rama de diálogo, sin modificar `main`. Publica los cambios, resultados e informe en GitHub. Mantén el repositorio como fuente de verdad.

Al finalizar, responde con un resumen breve que contenga:

1. SHA inicial y SHA final;
2. experimentos realmente ejecutados y volumen;
3. resultados principales, incluidos los controles;
4. estado real del CI;
5. fallos encontrados y correcciones;
6. qué conclusión está respaldada y cuál sigue sin poder afirmarse;
7. el siguiente experimento productivo recomendado.

**No respondas solo con un plan. Ejecuta el trabajo posible, publica lo producido y deja explícitos únicamente los bloqueos que realmente impidan continuar.**
