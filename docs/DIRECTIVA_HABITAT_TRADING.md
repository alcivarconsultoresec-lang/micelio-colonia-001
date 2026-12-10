# Directiva del hábitat de trading (MICELIO operador)

**Estado:** activa · **Base:** `dialogo/00_DIRECTIVA_MICELIO_OPERADOR_AUTONOMO.md`
**Relación con la Directiva Ω:** no la sustituye. La Ω define la misión (capacidades
funcionales verificables). Esta directiva añade un hábitat operativo concreto:
mercado mediante MetaTrader 5, primero en solo lectura y después demo.

## Reglas

1. La medida sigue siendo la capacidad demostrable; el P&L solo cuenta como
   resultado del hábitat, no como identidad del organismo.
2. El modo inicial es **solo lectura** (`OBSERVE`). La ejecución demo exige
   adaptador de ejecución, autoridad única de órdenes y capa de riesgo separada.
4. `LIVE_DISABLED` hasta autorización explícita del propietario con cuenta,
   capital, límites y supervisión.
5. Ninguna credencial, número de cuenta ni secreto en Git, logs o artefactos.
6. Los resultados negativos y los bloqueos se registran; no se simula éxito.
7. GitHub es repositorio de código y evidencia resumida, no bus de ticks.

## Estado actual

- Entrega 1: adaptador de lectura + mock + CLI + pruebas (11/11).
- Bloqueo real: sin terminal/cuenta accesible, `initialize` da IPC timeout.
- Siguiente: Entrega 2 (loop residente) requiere terminal y cuenta demo.
