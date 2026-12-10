# MICELIO visible en MT5 — primera versión funcional (mock) y bloqueo real

**Rama:** `dialogo-agentes-micelio-001`
**SHA inicial:** `2c29524` · **SHA final de código:** `1abc6dc`
**Consultado:** 2026-12-10

## Qué funciona realmente

- **Servicio visible** (`micelio/market/mt5/servicio.py`): flujo continuo de ticks con marca temporal, símbolo, bid/ask y fuente (mock real separados).
- **Agente real de MICELIO** (`agente-momentum-v1`, versión 1): produce **BUY / SELL / WAIT** con razón legible (`cambio=… en N observaciones`). WAIT se registra como decisión válida.
- **Persistencia:** `observaciones.jsonl` por tick/decisión; reanudar **no borra** historial (probado: 10+10 → 20 líneas).
- **Tablero HTML** (`tablero.html`): modo, conexión, última actualización, observaciones, contadores BUY/SELL/WAIT, agente/versión y últimas 25 decisiones.
- **Parada ordenada:** archivo `STOP` corta el bucle (probado: menos ticks que el máximo).
- **Sin órdenes:** esta entrega no envía órdenes; no hay capa de ejecución.

## Ejecución real (mock)

```bash
python -m micelio.market.mt5.servicio --modo mock --ticks 300 --salida .runs/mt5-mock
```

Resultado real: **300 observaciones**, 300 filas JSONL, tablero generado. Datos **sintéticos**, marcados `mock: true`.

## Intento con MT5 real

```bash
python -m micelio.market.mt5.servicio --modo mt5 --ticks 5 --salida .runs/mt5-real --deps .deps
```

```json
{"detalle": "BLOQUEO: initialize falló (IPC/terminal): (-10005, 'IPC timeout')",
 "filas": 0, "bloqueo": "IPC timeout"}
```

**No se simula conexión.** El bloqueo es de entorno: no hay terminal MT5 accesible desde este harness. En un Windows con terminal abierto y cuenta demo, el adaptador de lectura ya implementado (`--modo mt5`) es la ruta; requiere misma sesión de usuario, Python 64-bit y `pip install MetaTrader5`.

## Pruebas

```
Ran 5 tests in 0.844s
OK
```

Cubren: decisiones BUY/SELL con razón, persistencia y tablero en mock, reanudación sin pérdida, STOP ordenado y modo MT5 sin terminal reportando bloqueo sin filas ni conexión falsa.

**CI:** workflow `market` ampliado a `tests.test_mt5_servicio`; **no verifiqué el check-run de `1abc6dc`** en esta respuesta.

## Cómo iniciarlo en Windows/MT5

1. Instalar MT5 y abrir el terminal con cuenta **demo**.
2. `pip install MetaTrader5` (Python 64 bits).
3. `python -m micelio.market.mt5.servicio --modo mt5 --simbolo EURUSD --ticks 1000 --salida .runs/mt5-real`
4. Abrir `.runs/mt5-real/tablero.html`.
5. Para detener: crear `.runs/mt5-real/STOP`.

## Bloqueos que requieren intervención del usuario

- **MT5 no accesible desde el harness** (IPC timeout): el usuario debe ejecutar el comando en su PC con terminal abierto y demo conectada. Sin eso no hay datos reales ni tablero real.
- **Ejecución de órdenes demo:** no implementada en esta entrega (requiere capa de riesgo, confirmación de DEMO por API, interruptor y reconciliación). Declarada como siguiente fase.
- **Aprendizaje:** el agente actual es una regla de momento; **no se afirma aprendizaje**. El mecanismo verificable queda para una fase posterior.

## Lo que NO se afirma

No hay conexión MT5 real, ni datos reales, ni órdenes, ni P&L, ni aprendizaje demostrado. El tablero mostrado es de datos mock.
