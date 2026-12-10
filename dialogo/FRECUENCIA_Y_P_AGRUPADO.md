# p agrupado y control de frecuencia igualada — resultados

**Rama:** `dialogo-agentes-micelio-001` · **Base:** `d68d56c` · **Consultado:** 2026-12-10

## 1. p-valor coherente con el IC agrupado (audit-2, sin re-ejecutar)

Se recalculó el p del experimento `GAME001-pilot-audit-2` usando **bootstrap agrupado** por (modelo, semilla), el mismo que produce el IC. Resultado:

| Contraste | Media | IC95 agrupado | p agrupado | p_Holm |
|---|---:|---|---:|---:|
| agente − aleatorio | +4,520 | [3,937; 5,098] | 0,0000 | 0,0000 |
| agente − impulso | +3,982 | [3,413; 4,540] | 0,0000 | 0,0000 |
| **agente − WAIT** | **+0,153** | **[−0,251; +0,545]** | **0,4595** | **0,4595** |

**Corregida la incoherencia anterior:** p (0,4595) e IC agrupado (cruza cero) ahora coinciden. **El agente NO supera a WAIT**: el contraste es definitivamente **inconcluso**, no significativo.

## 2. ¿Aprende o solo evita costes? Control de frecuencia igualada

Se añadió la estrategia `frecuencia_igualada`: mismo número de operaciones que el agente, pero entradas/salidas elegidas al azar. Así se compara selección contra coste.

**Sintético** (3 modelos × 10 familias × 10 semillas = 300 pares):

```
media = +1,377  IC95 [1,013; 1,726]  p_bilateral = 0,0  positivos = 192/300
```

**Histórico real** (EURUSD/GBPUSD × 2 segmentos × 3 modelos = 12 pares):

```
media = +0,000174  IC95 [7,7e-05; 2,83e-04]  p_bilateral = 0,0005  positivos = 11/12
```

## 3. Lectura honesta

- En **sintético**, el agente supera al control de frecuencia igualada: **no es solo evitación de costes**; hay algo de selección.
- En **histórico real**, la ventaja también aparece (11/12 positivos), pero es **diminuta en magnitud** (0,00017 de equidad) y con **n=12**; no es evidencia de rentabilidad ni de capacidad de mercado.
- Sigue **sin superar a WAIT** en el piloto sintético y en la batería histórica; ganar a un control aleatorio no equivale a ganar dinero.
- El control de frecuencia es aproximado (mismo número de operaciones, no mismo perfil temporal exacto); declarado.

## 4. Qué cambió por la corrección

La única diferencia respecto a `GAME001-pilot-audit` es el p-valor: las medias e IC no cambian. La corrección **elimina una falsa significación** frente a WAIT; no altera la conclusión negativa.

## 5. Siguiente experimento de mayor valor

1. Extender el control de frecuencia igualada a **todas las semillas del piloto** (no 10) y a más segmentos HIST, con corte temporal reservado.
2. Añadir un control de **exposición equivalente** (tiempo en posición), no solo número de operaciones.
3. Solo si el agente supera a ambos controles y a WAIT de forma sostenida, ampliar la campaña.

## 6. Estado

- Código corregido: p agrupado en `campana.py`; estrategia de frecuencia en `sujetos.py`.
- Resultados crudos en `.runs/lab/GAME001-pilot-audit-2/resumen_agrupado.json` y `.runs/frecuencia/resultado.json` (locales).
- Sin test automatizado nuevo para la estrategia de frecuencia (declarado); los existentes 18/18 pasaban antes de este cambio.
