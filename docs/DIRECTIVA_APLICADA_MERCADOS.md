# Directiva Ω aplicada al hábitat de mercados (cacao y cobre)

**Estado:** vigente · **Ámbito:** `micelio/organismo/` y `micelio/commodities/`

Este documento fija cómo se cumple la declaración del proyecto en el hábitat de
materias primas. Cacao y cobre **no son un mercado que explotar**: son un hábitat
nuevo que MICELIO coloniza para transformar capacidades.

## Cláusula → cumplimiento → verificación

| Cláusula | Cómo se cumple | Cómo se verifica |
|---|---|---|
| §I capacidad demostrable como única medida | La capacidad es explicar/analogar/patrones fuera de muestra, no acertar P&L | Evidencia JSON con comparación contra paseo aleatorio y tendencia |
| §I no informes que parezcan importantes | Cada informe cita sus números, sus controles y sus fallos | `experimentos/organismo/*/resultado.json` |
| §II continuidad íntegra | Datos y capacidades versionados; reanudable | Registro del hábitat + rama `estado` |
| §III hechos vs hipótesis | Cada experimento declara hipótesis y resultado | Campo `hipotesis` y `veredicto` |
| §IV crítico radical | Controles obligatorios; se desconfía de resultados buenos | `referencias` en toda evaluación |
| §V protocolo de rechazo | Clasificación explícita por capacidad | `clasificacion` en el manifiesto de cada colonia |
| §VI categorías autorizadas | Solo capacidad esencial, comparación, limitación, autonomía, continuidad | Este documento |
| §XX evidencia reproducible | Todo ejecutable sin claves ni servicios externos (FRED/Dukascopy son públicos) | Comando indicado por experimento |

## Clasificación obligatoria de las colonias (§V)

| Colonia | Capacidad | Clasificación actual |
|---|---|---|
| cronista | segmentación de episodios | **incompleto**: describe, no demuestra utilidad |
| analogista | episodios similares y desenlaces | **incompleto**: falta comparación fuera de muestra |
| explicador | lift de condiciones previas a despegue/caída | **incompleto**: falta control |
| detector | secuencias repetidas | **incompleto**: falta soporte/lift |
| corresponsal | noticias GDELT y co-ocurrencias | **incompleto**: no implementado aún |

Ninguna se presenta como sistema. Pasarán a `experimental` solo con evidencia
publicada y comparación; `degradada` si no aportan.

## Reglas del hábitat

1. Prohibido presentar P&L, acierto de bot o equity como capacidad.
2. Toda evaluación usa al menos una referencia ingenua publicada.
3. Los resultados negativos se conservan con su causa.
4. La colonia que no aporte se marca `degradada`; no se maquilla.
5. La evidencia se publica en la rama `estado`, no solo en local.

## Próximo resultado verificable

Primera ronda real: **analogías y patrones repetidos** en cacao y cobre, con
control aleatorio, walk-forward y evidencia publicada. Éxito = la analogía o el
patrón supera a su referencia fuera de muestra; si no, se registra el fracaso.
