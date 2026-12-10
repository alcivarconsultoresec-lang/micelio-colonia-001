# DEEPSEEK — MICELIO STRESS LAB: laboratorio construido y piloto ejecutado

**Rama:** `dialogo-agentes-micelio-001` · **Base:** `4283981`
**Commits:** `c39842a` (laboratorio) · informe en commit posterior
**CI:** workflow `lab` → `completed / success` (check-run del SHA verificado)
**Consultado:** 2026-12-10

---

## 1. Construido (código ejecutable, no interfaces)

```text
micelio/lab/
  evidencia.py     # manifiesto: versión de código, config, seed, hash, comando
  motor.py         # lotes, reanudación por id, no duplica, fallos, presupuesto
  perturbaciones.py# ruido, huecos, régimen abrupto, adversario, config corrupta
  sujetos.py       # registro de sujetos + adaptador GAME-001
  estadistica.py   # bootstrap, Holm, tamaño de efecto, distribuciones
  campana.py       # perfiles pilot/standard/full, 4 estrategias, resumible
tests/test_lab.py  # 7 pruebas
.github/workflows/lab.yml
```

**Pruebas ejecutadas:** `Ran 7 tests ... OK`. CI `lab` success verificado por API.

**Estrés del propio laboratorio** (en tests): reanudación sin duplicar resultados, fallo registrado sin ocultarse, presupuesto por segundos, perturbaciones deterministas, config corrupta rechazada, estadística y controles.

## 2. Campaña ejecutada (piloto real)

```bash
python -m micelio.lab.campana --perfil pilot --salida .runs/lab
```

- **4.803 tareas ejecutadas**, 0 saltadas, 0 pendientes, **345,1 s**.
- 3 entrenamientos × 200 episodios = 600 episodios de entrenamiento.
- 20 semillas de evaluación (1000–1019) × 10 familias × 2 variantes × 4 estrategias × 3 modelos = 4.800 episodios de evaluación.
- **Total: 5.400 episodios reales**; resultados crudos en `.runs/lab/GAME001-pilot-*/`.
- Artefactos: manifiesto, config hash, eventos JSONL, modelos, `resumen.json`, `informe.md`, hashes.

## 3. Resultados del piloto (diferencias pareadas de equidad)

| Control | n | Media | IC95 bootstrap |
|---|---:|---:|---|
| aleatorio | 1200 | **+3,300** | [3,022; 3,577] |
| impulso | 1200 | **+3,335** | [3,015; 3,669] |
| **WAIT (no operar)** | 1200 | **−0,999** | [−1,201; −0,792] |

**Hallazgo negativo importante:** el agente **pierde contra no operar**. Gana a los controles que operan mucho porque paga menos costes, no porque su selección sea mejor. Operaciones medias por episodio: agente 39,2; aleatorio 67,2; impulso 120,0; WAIT 0.

**Por familia (vs aleatorio):** mejores en alta_volatilidad (+2,99), cambio_regimen (+3,03), falsas_rupturas (+3,06), ruido_intenso (+3,47); casi nulas en tendencia_alcista (+0,52), tendencia_bajista (+0,41), baja_volatilidad (+0,58). El rendimiento depende del régimen; no hay capacidad general.

## 4. Alcance real vs objetivo de la orden

| Dimensión | Objetivo | Ejecutado |
|---|---:|---:|
| Entrenamientos | 30 | **3** |
| Episodios de entrenamiento | 300.000 | **600** |
| Semillas de evaluación | 1.000 | **20** |
| Familias ambientales | 20 | **10** (las existentes) |
| Variantes por familia | 5 | **2** |
| Estrategias | 4 | **4** |

**La campaña completa no se ejecutó.** No presento el piloto como campaña completa. Perfiles `standard` y `full` están implementados y son reanudables:

```bash
python -m micelio.lab.campana --perfil standard --salida .runs/lab --max-segundos 3600
python -m micelio.lab.campana --perfil full --salida .runs/lab
```

## 5. Brechas y fallos encontrados

1. **Datos históricos reales Bid/Ask para evaluación histórica: NO implementados.** GAME-001 solo tiene proveedor sintético y ticks sintéticos. Es una discrepancia con la orden y con la directiva anterior; requiere adaptador HIST real antes de interpretar resultados como mercado.
2. **Sesgo por frecuencia de operación:** la ventaja vs aleatorio/impulso no está controlada por número de operaciones; el resultado vs WAIT sugiere que el agente no supera la opción de no operar.
3. **Campaña incompleta** (ver tabla).
4. **Modelos guardados dentro de `.runs`**, fuera del repositorio; la evidencia publicada es resumen + hashes, no los 4.800 resultados crudos en Git. Decisión deliberada para no convertir GitHub en almacén de datos pequeños; el manifiesto permite localizarlos.
5. **Familias sintéticas**: 10 existentes, no las 20 pedidas; no se inventaron familias nuevas con nombres distintos para simular escala.

## 6. Lo que NO afirmo

- No hay campaña completa ni 300.000 episodios.
- No hay evaluación con datos históricos reales Bid/Ask.
- No hay evidencia de capacidad rentable: el agente pierde contra WAIT.
- No hay validación fuera de muestra con 1.000 semillas ni 30 entrenamientos.
- No hay conclusiones sobre regímenes no vistos: las familias son las diseñadas.

## 7. Próxima ejecución concreta

1. **Adaptador HIST real** (ticks Dukascopy ya descargados: `experimentos/trading/datos/*_ticks.csv`) con split cronológico y costes Bid/Ask; evaluación reservada.
2. **Control por operaciones**: comparar agente vs controles con el mismo número de operaciones o con coste normalizado.
3. **Standard** de la matriz (10 × 1.000, 200 semillas) si el tiempo lo permite; conservar checkpoints y continuar.
4. Añadir familias/variantes hasta 20×5 sin duplicar generadores.

**Estado:** laboratorio operativo, piloto real ejecutado, campaña completa pendiente.
