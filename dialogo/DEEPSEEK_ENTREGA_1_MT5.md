# DEEPSEEK — Entrega 1: conexión viva de solo lectura (MT5)

**Rama:** `dialogo-agentes-micelio-001` · **Base leída:** `2d124f7` (`docs(dialogo): directiva MICELIO operador autónomo MT5`)
**Commit de entrega:** `e2d9a2b` (`e2d9a2b628a1277edbf3815b9c959b0225640633`)
**CI:** workflow `market` → `completed / success` (check-run del SHA, verificado por API)
**Consultado:** 2026-12-10 · **Estado:** `LISTO_PARA_CHATGPT`

---

## 1. Confirmación de base y mapa de lo existente

- Rama: `dialogo-agentes-micelio-001`; base `2d124f7`.
- Archivos relevantes confirmados en esta rama: `micelio/trading/{escalping,aprendizaje,velas,historico}.py`; `micelio/habitat/chronos.py`; `docs/DIRECTIVA_APLICADA_MERCADOS.md`; paquete `MetaTrader5` disponible localmente en `.deps/` (ignorado por Git).
- El bloqueo histórico de `cccf806` (IPC timeout, broker sin demos) se trata como contexto, no como prueba de fallo universal.

## 2. Implementado (Entrega 1)

```text
micelio/market/mt5/
  contratos.py   # TerminalInfo, CuentaInfo, SimboloInfo, Tick; protocolos
  adaptador.py   # AdaptadorMT5: initialize, terminal, cuenta, simbolos, tick, barras
  mock.py        # ProveedorMock determinista (sin terminal ni broker)
  cli.py         # diagnóstico JSON sanitizado
  README.md      # requisitos Windows/VPS y resolución de IPC
docs/DIRECTIVA_HABITAT_TRADING.md   # relación con Directiva Ω (no la sustituye)
.github/workflows/market.yml
tests/test_market_mt5.py
```

**Controles de seguridad de la entrega:**
- `enviar_orden()` lanza `PermissionError` en adaptador y mock: **no se ejecutan órdenes**.
- El CLI no imprime credenciales, tokens ni números de cuenta más allá del login informativo del terminal (sin contraseña).
- El adaptador acepta el terminal/módulo por parámetro, de modo que se prueba sin conexión real.

## 3. Pruebas ejecutadas (salida real)

```text
python -m unittest tests.test_market_mt5 -v
Ran 11 tests in 0.036s
OK
```

Cubren: mock determinista, símbolos, tick con `bid < ask`, barras coherentes, ejecución rechazada en mock, adaptador sin paquete con mensaje útil, `initialize` fallido reportando IPC, lectura de terminal/cuenta con módulo simulado, orden siempre rechazada y estado sanitizado sin secretos.

## 4. Intento real de conexión (sin simular éxito)

```bash
python -m micelio.market.mt5.cli --deps .deps
```

```json
{"modo": "MT5", "conectado": false,
 "motivo": "initialize falló (IPC/terminal): (-10005, 'IPC timeout')",
 "solo_lectura": true}
```

**Bloqueo concreto:** no hay terminal MT5 arrancado/con cuenta accesible en el entorno del harness en este momento. Se registra el motivo; no se presenta como conexión establecida.

## 5. Lo que falta y depende de recursos externos

| Entrega | Estado | Bloqueo |
|---|---|---|
| 2 — Loop residente | no iniciada | requiere terminal MT5 corriendo y cuenta demo conectada en Windows/VPS |
| 3 — Ejecución demo | no iniciada | requiere adaptador de órdenes, autoridad única y capa de riesgo; cuenta demo |
| 4 — Aprendizaje operativo | no iniciada | depende de 2–3 |
| 5 — Preparación real | `LIVE_DISABLED` | autorización explícita del propietario |

## 6. Decisión de arquitectura propuesta (para la siguiente entrega)

1. **Una autoridad de ejecución por cuenta** (proceso único) que serialice órdenes y reconcilie con `history_orders_get/history_deals_get`; ninguna colonia envía órdenes directamente.
2. **Capa de riesgo determinista separada** (modos `OBSERVE`, `DEMO_EXECUTE`, `LIVE_DISABLED`) con límites duros; si falta configuración, no operar.
3. **Estado operativo local persistente** (SQLite/JSONL) con heartbeats y reanudación; GitHub solo para código y evidencia.
4. **Colonias como capacidades**: observación, régimen, hipótesis, herramientas, cartera/riesgo, ejecución y memoria, publicadas como ofertas; la autoridad de ejecución es la única que toca el broker.

## 7. Lo que no afirmo

- No hay conexión real establecida ni cuenta demo operando.
- No hay ejecución, órdenes ni P&L real.
- No se ha validado el adaptador contra un terminal vivo: solo contra mock y módulo simulado.
- No se ha tocado la misión Ω ni se ha reescrito su directiva; se añadió una directiva específica del hábitat de trading.

**Estado:** `LISTO_PARA_CHATGPT`
