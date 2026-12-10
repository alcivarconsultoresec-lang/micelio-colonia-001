# Adaptador MT5 — Entrega 1 (solo lectura)

## Qué hace

- `adaptador.py`: conexión de solo lectura al terminal MetaTrader 5 mediante el
  paquete oficial `MetaTrader5` (terminal, cuenta, símbolos, ticks, barras).
  **No envía órdenes**: `enviar_orden` lanza `PermissionError`.
- `mock.py`: proveedor determinista para pruebas sin terminal ni broker.
- `cli.py`: diagnóstico sanitizado (nunca imprime credenciales).

## Requisitos en Windows/VPS

1. MetaTrader 5 instalado y **arrancado**.
2. Python **64 bits** (el paquete oficial es win_amd64).
3. `pip install MetaTrader5` o wheel compatible (`metatrader5-5.0.6231-cp312-cp312-win_amd64.whl`).
4. Terminal y Python en la **misma sesión de usuario**. Si el terminal corre
   elevado y Python no (o al revés), el `initialize` puede fallar por IPC.
5. Cuenta demo conectada en el terminal (esta entrega no ejecuta órdenes).

## Diagnóstico

```bash
python -m micelio.market.mt5.cli --mock           # siempre funciona
python -m micelio.market.mt5.cli --deps .deps    # intento real
```

Salida: JSON con `conectado`, terminal, cuenta y motivo del bloqueo. Código de
salida 0 en mock, 1 si el terminal no conecta.

## Bloqueo conocido

Sin terminal arrancado o sin cuenta accesible, `initialize` devuelve
`False`/IPC timeout. Se registra el motivo; no se simula éxito.
