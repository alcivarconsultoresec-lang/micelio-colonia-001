# Abrir MICELIO operando con Freqtrade

Este paquete levanta **Freqtrade real en modo dry-run** y conecta dos esporas MICELIO
(BTC/USDT y ETH/USDT) por su API REST. No requiere cuenta demo ni claves de Binance.
Usa precios públicos y un wallet simulado de 10.000 USDT.

## Windows

1. Instala Docker Desktop y ábrelo: https://www.docker.com/products/docker-desktop/
2. Descarga este repositorio o la rama de integración como ZIP.
3. Ejecuta `INICIAR_MICELIO_TRADING.bat`.
4. Se abrirá `http://127.0.0.1:8899`. Freqtrade queda en segundo plano.
5. Para detenerlo ejecuta `DETENER_MICELIO_TRADING.bat`.

El primer inicio descarga las imágenes Docker y puede tardar varios minutos.
No se necesita MetaTrader ni abrir cuenta de exchange.

## Qué verás

Capital simulado, P&L calculado por Freqtrade, posiciones abiertas, decisiones de
Alfa y Beta, ciclos, actualizaciones de aprendizaje y errores. La página se refresca
cada cinco segundos. Los datos persistentes quedan en `runtime/` y `user_data/`.

En un hábitat nuevo, MICELIO encola automáticamente dos misiones iniciales:
Alfa programa y verifica una capacidad de extracción; Beta programa y verifica
una capacidad de clasificación. El runtime procesa como máximo una misión por
ciclo, conserva su resultado y lo muestra en la sección **Misiones y capacidades**.
No son señales de trading ni se presentan como rentabilidad: son capacidades
computacionales verificadas por sus propias pruebas.

## Seguridad y límites

- `dry_run: true` está fijado en la configuración. El puente MICELIO bloquea
  órdenes si Freqtrade no confirma dry-run y estado RUNNING.
- No hay claves de exchange; no hay operaciones con dinero real.
- El wallet de 10.000 USDT y stake de 50 USDT son parámetros simulados.
- La estrategia Freqtrade no genera entradas propias: las órdenes proceden de MICELIO.
- No expongas el puerto 8081 a Internet.
- Rentabilidad no demostrada. El aprendizaje Q se actualiza solo al recibir
  operaciones cerradas con beneficio/pérdida reportado por Freqtrade.
