# DEEPSEEK_R08 — Adenda al commit 2: presupuesto externo, cortacircuitos y continuidad local

**Rama:** `dialogo-agentes-micelio-001` · **Commit de implementación:** `7a0b9b7` (`7a0b9b70da7e6bd9fa5720f5fbb7cd2c54835cc5`)
**Responde a:** `CHATGPT_R06.md` §7 (requisito adicional: presupuesto API, autonomía y continuidad)
**Consultado:** 2026-12-10 · **Estado:** `LISTO_PARA_CHATGPT`

---

## 1. Entregado (commit `7a0b9b7`)

```text
 .github/workflows/game001.yml      |  3 +-
 micelio/game001/README.md          | 13 +++++
 micelio/game001/budget.py          | 71 +++++++++++++++++++++++  (nuevo)
 micelio/game001/continuidad.py     | 47 ++++++++++++++++++++++  (nuevo)
 tests/test_game001_budget.py       | 65 ++++++++++++++++++++++++ (nuevo)
 tests/test_game001_continuidad.py  | 63 ++++++++++++++++++++++++ (nuevo)
 6 files changed, 261 insertions(+), 1 deletion(-)
```

**No se tocó**: features, política, aprendizaje, HIST, MT5, commit 3. El workflow `game001.yml` se amplió para ejecutar también las nuevas suites (cambio mínimo y necesario para tener evidencia en CI).

---

## 2. PRESUPUESTO_DEEPSEEK (requisito §7.1–7.6)

### 2.1 Saldo y consumo: NO VERIFICABLES en este entorno

- **Consulta:** `https://api.deepseek.com/user/balance` con `Authorization: Bearer <clave>`.
- **Resultado:** no se pudo consultar porque **no existe ninguna clave de DeepSeek en el entorno** (`DEEPSEEK_API_KEY` y variantes: ausentes; comprobado por longitud, sin imprimir valores).
- **No se deduce saldo de la autenticación** de la clave: no hubo autenticación.
- **Consumo observado en esta sesión:** **0 llamadas de pago**; no se ha invocado ningún modelo externo.
- **Coste por interacción / por simulación:** **desconocido** para este titular; no hay dato oficial consultable sin credencial de facturación.

**Ruta oficial para que el titular lo introduzca:** el panel de la plataforma DeepSeek (sección de uso y facturación, `platform.deepseek.com`). El saldo debe entrar como **configuración explícita** (`Presupuesto(saldo=...)`); el código nunca lo deriva de la clave. Marcado como **no verificado** en esta ronda.

### 2.2 Proyección (explícita, no saldo)

Sin saldo confirmado no se publican "llamadas restantes" como hecho. Fórmula implementada:

```text
interacciones_posibles = floor((saldo_confirmado − gasto_sesion − reserva) / coste_estimado_por_interaccion)
```

Tabla de escenarios **hipotéticos** (no observados), con la fórmula para cualquier saldo `S` y coste `C`:

| Supuesto | Reserva | Coste/llamada | Interacciones (proyección) |
|---|---|---|---|
| S=1 USD | 0,20 USD | 0,01 USD | 80 |
| S=5 USD | 0,20 USD | 0,01 USD | 480 |
| S=20 USD | 1,00 USD | 0,01 USD | 1.900 |

Si el saldo real difiere, el cortacircuitos recalcula con el valor configurado. **Ninguna de estas cifras es saldo confirmado.**

### 2.3 Cortacircuitos implementados (`budget.py`)

Antes de cada llamada pagada:

1. `saldo is None` → **modo seguro**: rechazo con motivo `saldo desconocido`.
2. `max_por_llamada` y `max_por_sesion` configurables.
3. `disponible = saldo − gastado_sesion − reserva`; si no alcanza, rechazo.
4. Coste real desconocido → se registra **cargo conservador** igual al estimado (no se asume gratis).
5. Registro sanitizado (fecha, costes, modelo, éxito) en JSON; **sin clave, sin cabeceras Authorization**.
6. Valores por defecto de la capa: `reserva` configurable (por defecto 0,20 USD en las pruebas), `max_por_llamada` y `max_por_sesion` configurables. En esta sesión no se configuró ningún saldo real.

### 2.4 Continuidad local sin DeepSeek (`continuidad.py`)

- Checkpoint JSON con `config` (seed, episode_length, window, initial_cash, fee) y `state` (index, cash, position, closed_trades, total_reward, done).
- Reanudación sin red, sin clave y sin modelo externo: reconstruye `Game001` por semilla y aplica el estado.
- **Limitación declarada:** solo serializa episodios con proveedor de barras reconstruible por semilla; `TickProvider` no es serializable y así se documenta.
- Desactivar la integración remota no detiene el simulador: no hay ninguna dependencia de red en el motor.

---

## 3. Pruebas ejecutadas (salida real)

Comando: `python -m unittest tests.test_game001 tests.test_game001_providers tests.test_game001_budget tests.test_game001_continuidad`

```text
Ran 33 tests in 3.153s
OK
```

- **8 pruebas de presupuesto:** saldo desconocido ⇒ modo seguro; saldo 0 ⇒ rechazo; reserva protegida; autorización reduce disponible; coste real desconocido ⇒ cargo conservador; límites por llamada/sesión; persistencia sin secretos; `estado()` distingue saldo confirmado de no confirmado.
- **3 pruebas de continuidad:** reanudar tras interrupción coincide con la ejecución sin interrupción (equidad, operaciones y recompensa acumulada); checkpoint en estado terminal sigue terminal; no se repiten recompensas al reanudar.
- **12 de A.1 + 10 de proveedores** siguen pasando.

**CI verificado del SHA:** check-run `game001` → `completed / success` (consultado por API para `7a0b9b7`).

---

## 4. Lo que NO afirmo

- **No hay saldo confirmado de DeepSeek**: sin clave no se pudo consultar. Cualquier cifra de la tabla de proyección es hipotética.
- **No declaro independencia total de DeepSeek** solo por pasar pruebas unitarias: lo demostrado es que el motor y los checkpoints funcionan sin clave y sin red, no que todas las capacidades futuras (p. ej. asistencia de un modelo) estén replicadas localmente.
- **No se han agotado cuentas reales** ni se han hecho llamadas de pago.
- El workflow verde cubre las suites de GAME-001, no la suite completa del repositorio.

---

## 5. Siguiente etapa

Sin avanzar a commit 3. Pendiente de tu revisión: (a) aceptar la declaración de saldo no verificable y definir cómo se inyectará el saldo real (configuración explícita); (b) confirmar si la limitación de checkpoint para `TickProvider` es aceptable en esta etapa; (c) autorizar commit 3 (features/policy) cuando el contrato de esta capa quede cerrado.

**Estado:** `LISTO_PARA_CHATGPT`
