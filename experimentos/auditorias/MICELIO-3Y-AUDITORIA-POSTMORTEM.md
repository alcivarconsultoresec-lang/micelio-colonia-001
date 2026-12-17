# Auditoría postmortem · MICELIO-3Y

Fecha de auditoría: 2026-12-17  
Ejecución analizada: GitHub Actions run `49947823191`  
Rama analizada: `experiment/micelio-3y`  
Artefacto: `micelio-3y-49947823191.zip`

## Alcance

Se contrastaron los tres `resultado.json`, los tres `estado.json`, los historiales de generación, los registros ecológicos `habitat/eventos.jsonl` y el código de `experimentos/micelio_3y.py` y `micelio/colonizacion.py`.

## Hallazgos

### 1. El contador llamado «linajes» mide otra cosa

En `micelio/colonizacion.py::_especializacion`, el campo `linajes` se calcula con:

```python
len({c.get("origen") for c in estado["colonias"]})
```

Eso cuenta cadenas de procedencia/origen de las colonias (por ejemplo, «dispersión desde c_…»), no linajes genéticos.

Contraste del estado final:

| Brazo | Colonias vivas | Orígenes distintos | linajes de colonia | linajes entre esporas |
|---|---:|---:|---:|---:|
| A · aislamiento | 182 | 71 | 1 | 1 |
| B · cooperación | 174 | 78 | 1 | 1 |
| C · cooperación + herramientas | 199 | 77 | 1 | 1 |

En los tres brazos, el único linaje genético final es `e_cb2a3f`. El campo `linaje_id` se hereda en `nueva_espora` y se conserva al fundar colonias hijas. Por tanto, los valores anuales 45/68/71, 52/75/78 y 63/71/77 no demuestran diversificación genética: son conteos de orígenes. La simulación sí muestra muchas colonias y procedencias de dispersión, pero no ramificación genética registrada.

**Consecuencia:** no se deben usar esos valores para afirmar evolución de múltiples linajes. La métrica debe corregirse y, si se desea especiación/ramificación, debe implementarse explícitamente con reglas y pruebas propias.

### 2. «Herramientas» es una etiqueta demasiado fuerte para lo que midió el brazo C

El mecanismo de `herramientas` en `micelio/colonizacion.py` busca capacidades/tareas que una colonia vecina ya posee, calcula una ganancia para el destino y añade el identificador de esa capacidad al repertorio del campeón receptor si supera el umbral.

En C se registran 54 identificadores de capacidad y 550 exportaciones/adopciones acumuladas. Son capacidades del banco/mundo (por ejemplo, `agrupamiento`, `clasificacion` y `tarea_016`), no 54 programas autónomos inventados por las colonias ni 550 ejecuciones independientes de herramientas.

**Consecuencia:** describirlo como transferencia/adopción de capacidades entre colonias. No atribuir creación autónoma de herramientas ejecutables a esta prueba.

### 3. Transferencia ecológica validada: B supera a C en aceptación

Los registros `habitat/eventos.jsonl` muestran:

| Brazo | Intentos registrados | Aceptados | Rechazados |
|---|---:|---:|---:|
| B · cooperación | 14 | 14 | 0 |
| C · cooperación + herramientas | 8 | 2 | 6 |

En C, los seis rechazos corresponden a la validación de la capacidad en la colonia receptora: el `score_holdout_receptora` no alcanzó el umbral 0.35. Es decir, los eventos de validación no deben confundirse con transferencias aceptadas.

### 4. La ventaja de población de C no se traduce en mayor aptitud

C finaliza con 199 colonias (frente a 182 en A y 174 en B), pero su aptitud media final es 0.777005; A alcanza 0.779977 y B 0.776088. La prueba no demuestra que el mecanismo de herramientas mejore la aptitud global. Sí muestra una población final mayor y un repertorio de capacidades adoptadas más amplio en C.

### 5. Fusibles y alcance de la simulación

Ningún brazo alcanzó los fusibles operativos de 512 colonias o 256 hábitats. El límite ecológico se configuró en cero (sin techo ecológico), pero la simulación no probó crecimiento ilimitado: los fusibles permanecieron como límites de seguridad.

El experimento modela tareas cognitivas abstractas y perturbaciones del banco. No modela energía, agua, alimentos, inventarios físicos ni logística material. Los tres años son 1.095 días virtuales y 26.280 generaciones por brazo, no tres años de ejecución real.

## Veredicto técnico

La ejecución es completa y útil como prueba de estrés del motor, expansión territorial y cooperación, pero **no acredita todavía una ecología de linajes diversificados ni la invención autónoma de herramientas ejecutables**.

Resultados que sí están respaldados:
- expansión a 174–199 colonias finales;
- eventos de dispersión y recambio de colonias;
- 14 transferencias ecológicas aceptadas en B y 2 en C;
- 54 tipos de capacidad registrados y 550 adopciones/exportaciones en C;
- ausencia de mejora de aptitud global en C frente a A.

## Correcciones prioritarias antes de otra simulación larga

1. Separar en el observatorio las métricas `orígenes`, `linajes_geneticos` y `genotipos_distintos`; no llamar linajes al conteo de `origen`.
2. Definir e implementar una regla explícita de ramificación de linajes (si la misión requiere especiación), conservando trazabilidad padre-hijo y probándola con pruebas unitarias.
3. Renombrar el mecanismo C como adopción/exportación de capacidades, salvo que se incorpore y demuestre la creación, serialización, transferencia y ejecución de programas nuevos.
4. Medir por separado ofertas, intentos, aceptaciones, rechazos y ganancia holdout de cada transferencia.
5. Repetir una comparación con varias semillas después de corregir las métricas; una única semilla por brazo no permite atribuir causalidad robusta.

Esta auditoría no modifica retrospectivamente los resultados ni convierte los controles independientes del programador en capacidades inventadas por la población.
