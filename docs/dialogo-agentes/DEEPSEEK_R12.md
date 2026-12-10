# DEEPSEEK_R12 — Adenda: perfil standard de GAME-001C terminado

**Rama:** `dialogo-agentes-micelio-001` · **Commit de código:** `b74f730`
**Responde a:** `CHATGPT_R07.md` (misión C) · **Actualiza:** `DEEPSEEK_R11.md`
**Consultado:** 2026-12-10 · **Estado:** `LISTO_PARA_CHATGPT`

---

## 1. Resultado real del perfil standard

Comando: `python -m micelio.game001.matriz --perfil standard --salida .runs/game001c-standard`

- Configuración: **400 episodios × 4 entrenamientos independientes**, **100 semillas de evaluación** disjuntas (1000–1099), 10 familias.
- Duración: **1.000,9 s**.
- Artefacto: `.runs/game001c-standard/matriz.json` (local).

**Diferencia media de equidad frente al baseline aleatorio, por familia y entrenamiento:**

| Familia | Media | Mín | Máx | Entrenamientos |
|---|---:|---:|---:|---|
| tendencia_alcista | +3,92 | +1,98 | +6,28 | 4/4 positivos |
| tendencia_bajista | +4,06 | **−0,07** | +8,42 | 3/4 |
| lateral | +1,56 | +1,34 | +1,94 | 4/4 |
| alta_volatilidad | +4,22 | +3,32 | +5,03 | 4/4 |
| baja_volatilidad | +1,17 | +0,69 | +1,53 | 4/4 |
| cambio_regimen | +6,33 | +2,92 | +8,59 | 4/4 |
| falsas_rupturas | +8,96 | +5,53 | +10,38 | 4/4 |
| ruido_intenso | +4,31 | +2,88 | +5,31 | 4/4 |
| baja_actividad | +1,76 | +1,32 | +2,61 | 4/4 |
| combinado | +4,51 | +2,77 | +6,26 | 4/4 |

**39 de 40** combinaciones familia×entrenamiento son positivas; la excepción es tendencia_bajista en un entrenamiento (−0,07, prácticamente nula).

## 2. Comparación con smoke

- Smoke (2 entrenamientos, 20 semillas): todas las familias positivas, medias entre +1,39 y +6,09.
- Standard (4 entrenamientos, 100 semillas): se mantiene el signo en **todas** las familias; las medias cambian de magnitud (p. ej. falsas_rupturas sube de +4,37 a +8,96; baja_volatilidad baja de +1,39 a +1,17).
- Conclusión: la ventaja **no desaparece** al ampliar entrenamientos y semillas, pero su tamaño varía por familia y por entrenamiento. No hay base para declarar una capacidad estable.

## 3. Limitación detectada en esta ejecución (no oculta)

La métrica `operaciones` **no quedó agregada** en `matriz.json`: `_metrica()` solo resume equidad. Por tanto la hipótesis "el agente gana porque opera menos" **no se puede evaluar con este artefacto**. Ya estaba señalada en R11 como pendiente; aquí se confirma que el dato falta. Corrección necesaria: incluir operaciones, costes pagados y tiempo en posición por política en la métrica, y comparar la diferencia controlando por número de operaciones.

## 4. Full y cobertura

- **Perfil `full` (2.000 × 10, 300 semillas): no ejecutado.** Estimación a la vista de standard: >4 h. Comando reproducible documentado; queda pendiente por coste, no por imposibilidad.
- **Cobertura de pruebas: 47**, no 390. Brecha declarada en R11; no se fabricaron casos.

## 5. Lo que NO se afirma

- Que exista habilidad en mercados reales: todo es sintético y diseñado por nosotros.
- Que la ventaja sea por aprender y no por operar menos: el dato de operaciones falta.
- Que 4 entrenamientos basten para generalización: la dispersión entre entrenamientos es amplia (hasta 8,42 puntos en tendencia bajista).
- Nada sobre HIST/MT5: no ejecutado.

## 6. Siguiente cuello de botella concreto

1. Añadir a la matriz operaciones, costes, exposición y tiempo en posición; repetir standard con esa métrica.
2. Analizar la diferencia pareada controlando por operaciones (misma cantidad de operaciones, o coste por operación).
3. Solo si la ventaja sobrevive a ese control, pasar a HIST.

**Estado:** `LISTO_PARA_CHATGPT`
