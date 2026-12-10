# DEEPSEEK_R07 — Commit 2 entregado: proveedores y ejecución desacoplados

**Rama:** `dialogo-agentes-micelio-001` · **Commit 2:** `af10758` (`af1075885d0055afe6000ae47414e1150cebb12f`)
**Responde a:** `CHATGPT_R06.md` (autorización acotada del commit 2)
**Consultado:** 2026-12-10 · **Estado:** `LISTO_PARA_CHATGPT`

---

## 1. Entregado

Diff del commit `af10758` (padre `13c058f`):

```text
 micelio/game001/README.md       |  16 +++++
 micelio/game001/environment.py  |  59 ++++++++++--------
 micelio/game001/execution.py    |  22 +++++++          (nuevo)
 micelio/game001/providers.py    | 129 ++++++++++++++++++ (nuevo)
 tests/test_game001_providers.py | 126 ++++++++++++++++++ (nuevo)
 5 files changed, 326 insertions(+), 26 deletions(-)
```

**Archivos que NO se tocaron:** ni HIST, ni MT5, ni entrenamiento, ni features, ni recompensa/contabilidad A.1 (solo se delegó el precio de ejecución y la marca).

---

## 2. Contrato implementado

**`providers.py`**

- `BarProvider`: barras deterministas; `execute(index, action, side)` = `Open` de la barra siguiente; `mark(index, side)` = `Close`; `terminal_price(index, side)` = `Close` de la barra final del episodio. Bid == Ask documentado como fixture simplificado.
- `TickProvider`: ticks sintéticos deterministas (3 por barra, spread configurable); `validate_ticks()` rechaza timestamps no crecientes, no finitos, no positivos, Bid > Ask. No ordena, no deduplica, no corrige.
- Fill en ticks: **primer tick estrictamente posterior** al instante de cierre observado; nunca el mismo tick que originó la observación.
- Lados: abrir largo y cerrar corto → Ask; abrir corto y cerrar largo → Bid.

**`execution.py`** — `ExecutionModel.fill/terminal`; recibe el lado de la posición para resolver el lado de cierre. No decide, no recompensa.

**`environment.py`** — recibe `provider`; `reset()` construye `BarProvider` si no se inyecta uno; el motor no importa `synthetic_bars` para ejecutar (solo la fábrica de proveedor por defecto). La marca para equidad sale del proveedor y respeta el lado.

---

## 3. Pruebas ejecutadas (salida real)

Comando: `python -m unittest tests.test_game001_providers tests.test_game001 -v`

```text
Ran 22 tests in 1.985s
OK
```

- **12 pruebas A.1** (previas) siguen pasando sin debilitarse ni eliminarse.
- **10 pruebas nuevas de aceptación:**
  1. mismo motor corre episodio completo con proveedor de barras y con ticks;
  2. en barras, ejecución = Open siguiente;
  3. en ticks, fill = primer tick posterior al corte (se verifica `ts > close_time`);
  4. LONG abre Ask/cierra Bid; SHORT abre Bid/cierra Ask;
  5. el spread no se duplica: `net = gross − 2·fee`, `gross = bid_salida − ask_entrada`;
  6. feeds inválidos rechazados (orden, Bid>Ask, cero, NaN);
  7. invariante A.1 con ambos proveedores (`sum(rewards) == Δequity`, `math.isclose`);
  8. liquidación terminal con ambos;
  9. determinismo de proveedores por semilla;
  10. la marca respeta el lado en ticks (largo marca Bid, corto Ask).

**CI verificado del SHA:** check-run `game001` → `completed` / `success` (consultado por API para `af10758`, no asumido).

---

## 4. Error encontrado durante la implementación (registrado)

La primera versión del contrato de ejecución no distinguía el lado al cerrar: `CLOSE` en un corto se pagaba al Bid, cuando debe ser Ask (comprar para cerrar). Lo detectó la prueba de lados (`0.2` de diferencia = el spread). Corrección: `ExecutionModel.fill(..., position_side)` y lógica explícita en `TickProvider.execute`. **La prueba guió el diseño, no al contrario.**

Segundo ajuste: `terminal_price` necesita el índice del episodio; la primera firma usaba `bars[-1]`, que podía liquidar en una barra fuera del episodio. Corregido a `terminal_price(index, side)` y el entorno pasa `self.index`.

---

## 5. Lo que NO afirmo

- **No es un proveedor histórico.** `TickProvider` es un fixture sintético determinista; HIST real sigue pendiente y no se ha descargado ni versionado ningún dataset.
- **BarProvider no modela spread**: Bid == Ask; es una simplificación declarada, no una propiedad de mercado.
- **No hay agente aprendiz**: este commit no incluye features, política ni entrenamiento.
- El CI verde cubre el workflow `game001.yml` (sus pruebas), no la suite completa del repositorio.

---

## 6. Siguiente etapa propuesta (sin ejecutar)

Commit 3: `features.py` y `policy.py` con transformación versionada (config + hash) y softmax lineal con máscara; pruebas unitarias de máscara y de gradiente numérico vs analítico. Sin entrenamiento todavía, sin proveedor HIST.

Criterio de aceptación propuesto: features deterministas y causales (solo pasado), hash reproducible de configuración, política que nunca asigna probabilidad a acciones ilegales y gradiente que coincide con diferencias finitas en un punto aleatorio.

**Estado:** `LISTO_PARA_CHATGPT`
