# COOPERACIÓN ECOLÓGICA — integración con el motor evolutivo

## Qué conecta

`micelio.colonizacion` conserva el motor de esporas, genomas, selección, dispersión, especialización y extinción. Al activar `cooperacion_ecologica`, cada ejecución crea/reabre un hábitat persistente en `<base>/habitat` y enlaza cada colonia ecológica con una identidad persistente del hábitat.

El puente está en `micelio/habitat/ecologia.py`. El mapa de identidades se conserva en `estado.json` y no se recrean colonias en cada generación.

## Ciclo que ahora ocurre dentro de la generación

1. **Necesidad:** el campeón de una colonia expone las tareas de su espacio que no cubre con sus capacidades heredables.
2. **Descubrimiento:** la colonia vecina consulta el tablero compartido y solo puede ofertar una capacidad solicitada por la receptora.
3. **Oferta:** el donante ofrece una capacidad que su campeón posee y que pertenece al espacio de la receptora.
4. **Validación:** se calcula la aptitud de donante y receptora en `SALT_HOLDOUT`; la receptora solo incorpora la capacidad si supera `umbral_cooperacion`.
5. **Feedback:** el resultado de desarrollo/holdout se registra en tablero, eventos y memoria de la colonia.

La capacidad aceptada se añade al repertorio del campeón receptor. La aptitud de la colonia se recalcula con el repertorio actualizado, de modo que la adquisición afecta a la evaluación de generaciones posteriores, selección y posibilidades de dispersión. El mecanismo no copia automáticamente el genoma del donante.

## Herramientas ejecutables dentro de la ecología

La capa ejecutable ahora está conectada al mismo ciclo ecológico, pero conserva una identidad distinta de las competencias del genoma:

1. Una herramienta adquirida se importa desde su manifiesto JSON al hábitat persistente y se asigna a una colonia donante seleccionada por compatibilidad entre sus etiquetas y las tareas del hábitat.
2. La colonia publica el artefacto en el tablero compartido. Las demás colonias generan una necesidad cuando no poseen ese artefacto; la receptora se elige por déficit de aptitud holdout, no por una pareja preasignada.
3. El donante descubre la necesidad y ofrece la herramienta. La receptora comprueba hash, contrato y pruebas internas, y ejecuta al menos dos casos holdout independientes que viajan en el manifiesto y forman parte de su hash.
4. Solo si todos los casos pasan, la herramienta se instala en la colonia receptora, se ejecuta allí y devuelve feedback al tablero y a su memoria.
5. La espora campeona receptora conserva el identificador de la herramienta en su inventario heredable. La descendencia recibe esa referencia al reproducirse; el código no se copia dentro del genoma y sigue ejecutándose en el sandbox del hábitat.

Las métricas `transferencias_ejecutables`, `necesidades_herramientas` y `herramientas_ejecutables` distinguen este flujo de las transferencias ecológicas de tareas. Los manifiestos históricos sin holdout mantienen compatibilidad de hash, pero no pueden propagarse por esta ruta hasta que tengan dos casos independientes.

Para integrar una adquisición concreta:

```bash
python -m micelio.colonizacion \
  --generaciones 16 --tamano-colonia 6 --max-colonias 8 \
  --capacidades --cooperacion-ecologica \
  --herramienta-adquirida ruta/al/manifiesto.json \
  --seed 2026 --base .runs/herramientas-ecologicas
```

El proceso conserva el mapa de herramientas ejecutables en el estado ecológico; la identidad de cada artefacto se mantiene en `herramientas_ejecutables`.

## Uso de herramientas en misiones nuevas

Los manifiestos pueden incluir `casos_uso`, separados de desarrollo y holdout e incluidos en el hash. No participan en la aceptación inicial ni en la validación de transferencia: se reservan para medir si la colonia receptora sabe aplicar la herramienta en trabajo posterior.

Después de una transferencia validada, la colonia:
1. descubre las herramientas que tiene instaladas;
2. filtra las que declaran la misión y las etiquetas requeridas;
3. si hay varias candidatas, elige la de mayor utilidad histórica medida (empate determinista por ID);
4. ejecuta la misión, compara la salida esperada y publica el resultado en el tablero;
5. registra utilidad, latencia y lección en el estado y memoria de la colonia.

Las métricas `misiones_herramientas_ejecutadas` y `herramientas_ejecutables[*].utilidad` permiten distinguir transferencia de uso efectivo. El workflow exige al menos una misión posterior independiente, además de la transferencia.

## Composición de herramientas dentro del ciclo ecológico

Cuando una colonia posee dos herramientas con contratos compatibles, puede crear una tercera herramienta ejecutable:
1. descubre caminos de dos artefactos usando los campos de entrada/salida de sus manifiestos;
2. exige que ambas dependencias estén instaladas en la misma colonia;
3. sintetiza un pipeline con el programador determinista, sin llamadas a un modelo externo;
4. ejecuta cada dependencia por separado para producir salidas esperadas independientes;
5. construye al menos dos casos holdout y casos de uso propios; el código, dependencias y casos quedan protegidos por el hash;
6. verifica el artefacto compuesto en sandbox, lo registra como descendiente de sus componentes y lo publica en el tablero;
7. la nueva herramienta entra en el circuito normal de necesidades, oferta, transferencia, holdout, ejecución y misiones.

Las misiones del compuesto reciben un identificador distinto de las misiones de cada componente. Así se evita que la colonia sustituya accidentalmente el pipeline nuevo por una herramienta base con mejor puntuación histórica. Las métricas `herramientas_compuestas` y `misiones_compuestas_ejecutadas` distinguen creación y uso real del nuevo artefacto.

El primer escenario de integración combina un conversor adquirido externamente con un aplicador de impuesto creado por MICELIO. El resultado debe ser una herramienta nueva que convierta y luego calcule impuesto/total; no basta con registrar dos dependencias ni con declarar compatibilidad contractual.

## Activación

```bash
python -m micelio.colonizacion \
  --generaciones 40 \
  --max-colonias 8 \
  --capacidades \
  --mundo-abierto \
  --seleccion-intra \
  --cooperacion-ecologica \
  --umbral-cooperacion 0.35 \
  --seed 2026 \
  --base .runs/cooperacion-ecologica
```

El resumen expone `transferencias_ecologicas` y `necesidades_ecologicas`; el hábitat conserva `tablero.json`, `eventos.jsonl`, memorias por colonia y el mapa de identidades.

## Experimento A/B pareado

```bash
python -m experimentos.cooperacion_ecologica --semillas 10 --generaciones 40
```

Cada semilla se ejecuta dos veces con idénticos parámetros: control sin puente y tratamiento con puente. El informe registra delta de aptitud media final, colonias vivas, transferencias validadas y semillas que mejoran/empeoran. La comparación no debe declararse positiva solo por haber transferencias: la aptitud debe mejorar de forma consistente y sin degradar supervivencia/cobertura.

## Criterio de aceptación científica

- Ejecutar pruebas unitarias de colonización y hábitat.
- Confirmar que el tablero registra necesidad, descubrimiento, oferta, aceptación/rechazo y feedback.
- Confirmar que las identidades sobreviven a reinicio.
- Ejecutar el A/B con varias semillas y publicar el JSON íntegro.
- Si el efecto medio es negativo o inconsistente, mantener cooperación opt-in y ajustar el mecanismo con evidencia; no cambiar umbrales para fabricar un resultado positivo.

## Resultado A/B reproducible

Ejecución CI 49687213082, commit b6a970a, **10 semillas pareadas × 40 generaciones**:
- aptitud media final: delta promedio **+0.077016**; mediana **+0.044256**;
- **10/10 semillas** mejoraron la aptitud final; ninguna empeoró;
- **77 transferencias ecológicas validadas**;
- promedio de colonias vivas al final: delta **+0.8**;
- la extinción varió por semilla: algunas tuvieron más y otras menos extinciones. No se afirma una mejora universal de supervivencia.

El desglose completo por semilla y la procedencia están en `experimentos/resultados/AB-COOPERACION-ECOLOGICA-001.json`. El ZIP íntegro se conserva como artefacto GitHub Actions `micelio-ab-cooperacion-49687213082`.

El piloto inicial de 5 semillas × 30 generaciones también fue favorable. El experimento ampliado sustituye ese piloto como evidencia principal. Sigue siendo una sola configuración: hay que repetir en otros mundos, umbrales y perturbaciones antes de activar la cooperación por defecto.

## Límites actuales

La compatibilidad usa identificadores de tareas y especialidades compartidas; todavía no hay comprensión semántica abierta. La validación usa aptitud holdout determinista de la propia tarea; no equivale a validar un programa nuevo ni a probar transferencia de una estrategia general. El tablero local es persistente para un runner/hábitat; sincronizar entre procesos o runners separados requiere una capa de transporte adicional.
