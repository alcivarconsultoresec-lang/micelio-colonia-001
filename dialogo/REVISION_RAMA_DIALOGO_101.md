# Revisión de la rama diálogo y continuidad productiva GAME-001

**Rama:** `dialogo-agentes-micelio-001` · **Base revisada:** `b90f3cd` · **Nuevo commit remoto recibido:** `a812539` (prompt de continuidad)
**Consultado:** 2026-12-10

---

## 1. Estado verificado

- HEAD remoto al empezar: `a812539`; único archivo nuevo desde `b90f3cd`: `dialogo/PROMPT_CONTINUIDAD_PRODUCTIVA_GAME001.md`.
- **CI del commit auditado `b90f3cd` verificado por API:** check-runs `game001` y `lab` → `completed / success`.
- Cumplidos los bloqueos inmediatos: proveedor HIST real, p bilateral en código, tests H1/H2, estimando agrupado documentado.

## 2. Re-ejecución `GAME001-pilot-audit-2`

Misma configuración, datos y semillas que `GAME001-pilot-audit`; solo cambia el cálculo del p-valor.

- **7.203 tareas, 0 fallidas, estado completo, 502,49 s.**
- Medias e IC agrupados **idénticos** a `GAME001-pilot-audit` (la corrección no cambia los estimandos, solo el p-valor).

| Contraste | Media | IC95 agrupado | p_Holm (nuevo) |
|---|---:|---|---:|
| agente − aleatorio | +4,520 | [3,937; 5,098] | 0,000 |
| agente − impulso | +3,982 | [3,413; 4,540] | 0,000 |
| **agente − WAIT** | **+0,153** | **[−0,251; +0,545]** | **0,042** |

**Incoherencia que no oculto:** el p bilateral se calcula con bootstrap **iid** sobre las diferencias, mientras el IC reportado es **agrupado** por (modelo, semilla). Por eso WAIT aparece con p=0,042 pero IC que cruza cero. **No se puede afirmar que el agente supere a WAIT**: el contraste es **inconcluso** hasta calcular el p con el mismo bootstrap agrupado. Queda como bloqueo estadístico mínimo.

## 3. Comparación de las tres versiones

| Versión | vs aleatorio | vs impulso | vs WAIT |
|---|---:|---:|---:|
| Original (`68eebaa`) | +3,30 | +3,34 | **−1,00** |
| Corregido (`eba247b`) | +4,52 | +3,98 | +0,15 |
| Con p bilateral (`audit-2`) | +4,52 | +3,98 | +0,15 (inconcluso) |

La corrección cambió la comparación con WAIT de negativa a inconclusa; no la convirtió en positiva.

## 4. Batería histórica real Bid/Ask

2 símbolos (EURUSD, GBPUSD) × 2 segmentos de test cronológicos × 3 modelos del piloto × 4 estrategias.

- **Ningún modelo supera de forma consistente a WAIT.** Casos: un modelo operó 0 veces y empató con WAIT; el mejor caso (GBPUSD test_b, modelo 3) ganó +0,00084 con 42 operaciones; la mayoría perdió contra WAIT.
- Aleatorio e impulso pierden más por pagar spread; el agente pierde menos que ellos pero no supera no operar.
- Spread ya incluido en Bid/Ask; coste adicional explícito = 0. Muestra pequeña y modelos entrenados en sintético.

## 5. Qué aprendimos / quéNO

- **Aprendido:** la ventaja frente a controles activos es consistente en sintético, pero **desaparece frente a no operar**; en histórico real, ningún modelo supera a WAIT de forma defendible. El agente tiende a operar menos, no mejor.
- **No demostrado:** rentabilidad, capacidad de mercado, generalización a regímenes no vistos, campaña completa (30×10.000, 1.000 semillas, 20×5 familias).

## 6. Siguiente experimento de mayor valor

**Bloqueo estadístico mínimo:** recalcular el p-valor con bootstrap agrupado (mismas unidades modelo/semilla) para que p e IC sean coherentes; sin re-ejecutar episodios.

**Luego:** experimento discriminante de "¿aprende o solo evita costes?": comparar el agente con un control de **frecuencia de operación igualada** (mismas operaciones, otras elegidas al azar) en sintético y en HIST. Si el agente no supera ese control, la ventaja es coste, no selección. Solo si lo supera tiene sentido ampliar la campaña.

## 7. Estado de publicación

- Cambios de código `b90f3cd` ya en remoto; CI verde verificado.
- Resultados crudos en `.runs/lab/GAME001-pilot-audit-2/` y `.runs/hist-battery/` (locales, no versionados); este informe los resume.
- Resultados anteriores conservados sin sobrescribir.

**Estado:** continuidad ejecutada; pendiente el p agrupado y el control de frecuencia igualada.
