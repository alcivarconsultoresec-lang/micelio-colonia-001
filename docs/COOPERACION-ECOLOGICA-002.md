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

**Importante:** aquí una capacidad ecológica es una competencia/tarea heredable del simulador, no un artefacto Python ejecutable. La transferencia de herramientas ejecutables del hábitat sigue siendo un mecanismo separado y más estricto.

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

## Resultado piloto ya ejecutado

Ejecución CI 49686953221, commit 7dccbc1, 5 semillas pareadas × 30 generaciones:
- aptitud media final: delta promedio **+0.076973**; mediana **+0.050654**;
- 5/5 semillas mejoraron aptitud;
- 31 transferencias ecológicas validadas;
- colonias vivas al final: delta medio **+0.6**;
- una semilla tuvo una extinción adicional en el brazo cooperativo, así que el resultado no permite afirmar que la supervivencia mejore en todos los casos.

El desglose por semilla y la procedencia están en `experimentos/resultados/AB-COOPERACION-ECOLOGICA-001.json`. El ZIP íntegro se conservó como artefacto de GitHub Actions `micelio-ab-cooperacion-49686953221`.

Es un resultado piloto favorable, no una prueba general. La siguiente evaluación debe ampliar semillas, repetir con otros umbrales y comparar también cobertura y estabilidad a largo plazo.

## Límites actuales

La compatibilidad usa identificadores de tareas y especialidades compartidas; todavía no hay comprensión semántica abierta. La validación usa aptitud holdout determinista de la propia tarea; no equivale a validar un programa nuevo ni a probar transferencia de una estrategia general. El tablero local es persistente para un runner/hábitat; sincronizar entre procesos o runners separados requiere una capa de transporte adicional.
