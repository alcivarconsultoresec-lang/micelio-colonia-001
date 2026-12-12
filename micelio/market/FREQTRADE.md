# MICELIO ↔ Freqtrade

Freqtrade es la plataforma externa de ejecución simulada. Freqtrade mantiene el
feed de mercado, el motor de órdenes, fills, posiciones, comisiones, wallet,
persistencia y P&L. MICELIO conserva la política de aprendizaje y se conecta
por la REST API oficial.

## Instalación de Freqtrade

Repositorio oficial: https://github.com/freqtrade/freqtrade

En Linux, instalar desde la versión estable 2026.11 siguiendo su guía oficial.
La instalación nativa requiere Python compatible y dependencias del sistema.
La instalación Docker es otra opción soportada oficialmente.

## Configuración mínima de simulación

Usar una configuración equivalente a:

- `dry_run: true`
- `dry_run_wallet: 10000`
- `stake_currency: USDT`
- `exchange.name: binance`
- whitelist inicial: `BTC/USDT`, `ETH/USDT`
- API REST habilitada en localhost.
- `force_entry_enable: true` para aceptar órdenes simuladas enviadas por MICELIO.
- sin claves de exchange.

No poner la API REST a disposición pública. Mantenerla en localhost o detrás de
una red privada autenticada. Nunca publicar la contraseña ni el JWT secret.

## Conectar MICELIO

Variables de entorno:

```bash
MICELIO_FREQTRADE_URL=http://127.0.0.1:8081
MICELIO_FREQTRADE_USER=micelio
MICELIO_FREQTRADE_PASSWORD=<contraseña local de Freqtrade>
```

Diagnóstico de conexión:

```bash
python -m micelio.market.freqtrade
```

Uso desde código:

```python
from micelio.market.freqtrade import FreqtradeClient

motor = FreqtradeClient()
estado = motor.estado()  # estado, pares, wallet, posiciones y P&L

# Estas operaciones se bloquean si la instancia no confirma dry_run=True.
orden = motor.abrir("BTC/USDT", stake_amount=50, tag="espora-alfa")
motor.cerrar(orden["trade_id"])
```

## Barreras de seguridad incluidas

- El puente verifica en cada operación que Freqtrade esté en `dry_run`.
- Exige que el motor esté en estado `running`.
- Exige `force_entry_enable`.
- Solo admite pares incluidos en la whitelist.
- La primera versión admite solo LONG en spot; no simula SHORT con una orden BUY.
- No contiene claves de exchange ni credenciales por defecto.
- Las pruebas usan un cliente falso y no transmiten órdenes.

## Estado y alcance

El cliente REST y sus pruebas de seguridad están incorporados en MICELIO.
La validación de integración debe distinguir tres estados:
1. API conectada y motor en ejecución.
2. MICELIO envía una señal y Freqtrade registra una operación dry-run.
3. Freqtrade informa el fill, la posición y el resultado; MICELIO aprende de ese
   resultado.

El estado 1 no debe presentarse como si demostrara los estados 2 o 3.


## Bucle de esporas conectado (Q-learning → Freqtrade → recompensa)

El bucle experimental está en `micelio.market.freqtrade_colonia`.
Dos esporas independientes gestionan BTC/USDT y ETH/USDT:

```bash
MICELIO_FREQTRADE_URL=http://127.0.0.1:8081 \
MICELIO_FREQTRADE_USER=micelio \
MICELIO_FREQTRADE_PASSWORD=<contraseña> \
python -m micelio.market.freqtrade_colonia
```

Cada espora:
- observa bid/ask públicos y codifica tendencia/spread como estado;
- elige WAIT o BUY cuando está FLAT, WAIT o CLOSE cuando tiene su posición;
- solo abre LONG en Spot, con stake fijo configurable (por defecto 50 USDT);
- identifica sus operaciones mediante `entry_tag` propio;
- consulta el historial de Freqtrade y aprende usando `profit_abs` del trade cerrado;
- persiste su tabla Q y el registro de operaciones procesadas en `.runs/freqtrade-colonia/`.

La política no entrena con P&L inventado ni con el precio de pantalla: la recompensa
se obtiene del trade cerrado que Freqtrade devuelve por su API. Las órdenes,
fills, comisiones, posiciones y P&L pertenecen al simulador externo.

Para una prueba breve, ejecutar el módulo en un entorno Freqtrade configurado en
dry-run. No ejecutar dos instancias de la colonia simultáneamente sobre la misma
wallet. El experimento no demuestra rentabilidad; demuestra el circuito de
decisión, ejecución simulada y realimentación de aprendizaje.


## Integración con el núcleo del hábitat MICELIO

La colonia de mercado ya no tiene que ejecutarse como organismo paralelo. El
adaptador `micelio.habitat.freqtrade.HabitatFreqtrade` registra las esporas
dentro del núcleo persistente `Habitat`:

- crea o recupera las colonias especializadas `espora-alfa` y `espora-beta`;
- conserva el identificador de cada colonia y su identidad de espora;
- delega las decisiones y órdenes en `ColoniaFreqtrade` (sin duplicar el motor);
- registra cada ciclo en el diario de eventos y en el checkpoint del hábitat;
- cuando detecta nuevas actualizaciones Q procedentes de operaciones cerradas,
  escribe una lección en la memoria de la colonia y publica el resultado en el
  tablero compartido;
- expone un estado combinado del hábitat y del mercado y puede generar el
  observatorio HTML existente.

Ejemplo de arranque desde Python:

```python
from micelio.habitat.freqtrade import HabitatFreqtrade

organismo = HabitatFreqtrade(".runs/habitat-freqtrade")
print(organismo.estado())
organismo.ciclo()  # una ronda; el adaptador consulta el mercado y Freqtrade
organismo.generar_observatorio(".runs/habitat-freqtrade/observatorio.html")
```

La raíz del hábitat conserva identidades, memorias, eventos y checkpoints.
Las tablas Q y el registro de operaciones procesadas permanecen en el subdirectorio
de integración de Freqtrade, bajo esa misma raíz. La integración no declara
todavía conectados Planificador, CHRONOS, GAME-001, Stress Lab, cooperación entre
esporas ni adquisición de herramientas: esos son los siguientes órganos a
integrar, no capacidades que deban darse por conectadas.
