# Auditoría GitHub y plan de integración — 2026-12-11

## Estado de esta intervención

Esta revisión se realizó sobre el repositorio remoto `alcivarconsultoresec-lang/micelio-colonia-001`.
No se cambió la rama predeterminada, no se fusionaron ramas y no se eliminó ningún historial.

Se creó una rama de recuperación:
- `rescate/dialogo-agentes-2026-12-11` — punto de recuperación de `dialogo-agentes-micelio-001`.

Los cambios correctivos se trabajan en:
- `integracion/mercado-contabilidad-2026-12-11`.

PR abierto:
- #2 — corrección contable del motor de mercado y pruebas de regresión.

## 1. Ramas observadas

Rama predeterminada actual: `habitat-v1`.

| Rama | Comparación con habitat-v1 | Observación |
|---|---:|---|
| `habitat-v1` | idéntica | línea predeterminada |
| `dialogo-agentes-micelio-001` | 75 commits por delante, 0 detrás | contiene desarrollo experimental y operativo reciente |
| `intervencion-continuidad-20261210` | 3 por delante, 10 detrás | historia divergente con ancestro común en `c45fbce1...` |
| `v8.1-auditoria` | 0 por delante, 36 detrás | línea histórica anterior |
| `main` | sin ancestro común | historia independiente de snapshots de evolución |
| `estado` | sin ancestro común | rama de datos/estado persistido, no rama de código |

Inventario de árboles consultados:
- `dialogo-agentes-micelio-001`: 942 entradas, árbol no truncado.
- `habitat-v1`: 728 entradas, árbol no truncado.
- `v8.1-auditoria`: 192 entradas, árbol no truncado.
- `main`: 55 entradas, árbol no truncado.
- `estado`: 319 entradas, árbol no truncado.

Los números de commits visibles en la API de historial son páginas de resultados; no se presentan como el total histórico. La comparación Git es la evidencia utilizada para los valores ahead/behind.

## 2. Secuencia reciente en dialogo-agentes-micelio-001

La secuencia de commits más reciente muestra estos cambios de dirección:

- `e2d9a2b6`: adaptador MT5 de solo lectura, mock y diagnóstico.
- `1abc6dc8`: primera interfaz de operador MT5 con flujo BUY/SELL/WAIT.
- `b6068edd`: informe que registra bloqueo real de la conexión.
- `20946d4e`: proveedor público Dukascopy.
- `5b4340ea`: primera espora Q-learning con control congelado.
- `bd02a34a`: hábitat Gymnasium/CartPole.
- `4681eb4f`: operación observable en Gymnasium.
- `cc5209f8`: nueva operación sobre Binance Public API.
- `30e8ae3a`: ajuste de tamaño de posición y contabilidad.
- `5c8f6486`: ventana nativa de MICELIO para el motor Binance.

Conclusión: el desarrollo sí produjo un entorno externo de aprendizaje en Gymnasium/CartPole, pero la ventana de trading mostrada al propietario corresponde a un motor propio de posiciones simuladas sobre precios de Binance. No es Hummingbot, Quantower, Sierra Chart ni MetaTrader.

## 3. Diferencia entre las implementaciones

### MetaTrader 5
`micelio/market/mt5/adaptador.py` declara explícitamente que la entrega es de solo lectura. El método `enviar_orden` rechaza las órdenes. El adaptador permite leer terminal, cuenta, símbolos, ticks y barras. No acredita una operación demo ejecutada.

### Binance
`micelio/operacion/mercado.py` consulta el endpoint público `ticker/bookTicker` y mantiene posiciones simuladas dentro de MICELIO. No transmite órdenes a una plataforma de trading independiente. El código construye además su propia interfaz HTTP/Tkinter.

### Gymnasium
`micelio/operacion/servidor.py` sí integra MICELIO con Gymnasium 1.4.0 / CartPole-v1. Es un entorno externo de control/aprendizaje, pero no es un simulador de trading.

## 4. CI: hallazgos verificados

En `dialogo-agentes-micelio-001` se localizaron diez workflows:
`colonia-nucleo.yml`, `estres.yml`, `habitat.yml`, `cognitivas.yml`, `mega-cognicion.yml`, `market.yml`, `game001.yml`, `lab.yml`, `spore.yml` y `micelio-ci.yml`.

Hallazgo crítico: los workflows de misión/experimento usan patrones `set +e` y `exit 0` que permiten registrar errores y terminar el paso como exitoso. Conteos de patrones encontrados en los archivos inspeccionados:

| Workflow | `set +e` | `exit 0` |
|---|---:|---:|
| colonia-nucleo.yml | 7 | 8 |
| estres.yml | 2 | 2 |
| habitat.yml | 11 | 11 |
| cognitivas.yml | 3 | 4 |
| mega-cognicion.yml | 2 | 4 |
| market.yml | 0 | 0 |
| game001.yml | 0 | 0 |
| lab.yml | 0 | 0 |
| spore.yml | 0 | 0 |
| micelio-ci.yml | 0 | 0 |

Estos patrones no prueban que cada ejecución haya fallado; sí demuestran que varios pasos críticos no propagan los errores al estado final del workflow. Deben sustituirse por manejo explícito de casos esperados y códigos de salida no cero para fallos reales.

Otros hallazgos:
- Los workflows de mercado, GAME-001, laboratorio y esporas se disparan principalmente por push a `dialogo-agentes-micelio-001` o por ejecución manual.
- `micelio-ci.yml` incluye pull_request y una suite completa determinista, además de una corrida de colonia y autorrecursividad.
- `colonia-nucleo.yml` tolera que no exista la rama `estado`, pero también fuerza éxito después de restaurar, avanzar, medir, guardar y publicar.
- Los workflows de experimentos de estrés, hábitat y cognición también fuerzan éxito en bloques que deberían diferenciar fallo, omisión por falta de credenciales y éxito.

## 5. Corrección implementada en PR #2

Se encontró que, al cerrar una posición en `micelio/operacion/mercado.py`, el resultado realizado se acumulaba en `self.realizado`, pero no se acreditaba a `self.equity`. Además, la comisión de salida no se descontaba y el resultado realizado no incluía correctamente ambas comisiones.

En la rama `integracion/mercado-contabilidad-2026-12-11`:
- se acredita al equity el P&L bruto menos la comisión de salida;
- el resultado realizado registra P&L neto de comisión de entrada y salida;
- se conserva la comisión de entrada en el estado persistido;
- se agregan tres pruebas de regresión para LONG, SHORT y no duplicación del resultado;
- se incorpora la prueba al workflow de mercado y se habilita su disparo en pull_request.

### Resultado CI del PR #2

Ejecución `Market MT5 tests`:
- Run: `48867651472`
- Estado: success.
- Job: success.
- Resultado: 21 tests ejecutados, 21 OK.
- Incluye las tres pruebas nuevas de contabilidad.

La suite general `MICELIO CI` del PR #2 se encontraba en ejecución al redactar esta nota. No se declara aprobada hasta recibir su conclusión final.

## 6. Decisiones de integración

No se debe fusionar `main`, `estado`, `v8.1-auditoria` ni `intervencion-continuidad-20261210` a ciegas.

Orden recomendado:
1. Mantener las ramas y la rama de rescate intactas.
2. Completar el PR #2 y obtener el resultado final de `MICELIO CI`.
3. Corregir los workflows fail-open de misión/experimentos, empezando por `colonia-nucleo.yml`.
4. Definir una rama canónica para el código y una rama separada para estado/datos.
5. Adoptar una plataforma de trading open source existente. No crear otra interfaz ni otro motor como sustituto.
6. Integrar MICELIO mediante la API/adapter oficial de la plataforma y validar dentro del propio simulador: feed, órdenes, fills, posiciones, P&L, persistencia y desconexión/reconexión.
7. Fusionar únicamente mediante PR con checks requeridos.

## 7. Límites de esta auditoría

La revisión consultó las seis ramas, relaciones Git, árboles recursivos, historial reciente, workflows y archivos centrales de operación. No equivale a inspeccionar línea por línea cada objeto de los historiales completos ni a ejecutar la suite en el PC Windows del propietario. Los estados CI citados son los resultados remotos de GitHub Actions, no pruebas de una instalación local.

No se ha modificado la rama predeterminada ni se ha fusionado el PR #2.
