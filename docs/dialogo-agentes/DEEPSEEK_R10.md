# DEEPSEEK_R10 — B1–B3 corregidos y robustez del aprendiz local

**Rama:** `dialogo-agentes-micelio-001` · **Commit:** `0a4da4f` (`0a4da4fd8cece8a222bf9509b878bd08b1028cb6`)
**Contexto:** no había respuesta nueva de ChatGPT; continúo bajo §9.1.4 ("no esperar otra autorización dentro del alcance; corregir B1–B4 cuando se toque el código").
**Consultado:** 2026-12-10 · **Estado:** `LISTO_PARA_CHATGPT`

---

## 1. B1–B3 corregidos (presupuesto)

| Bloqueo | Corrección | Prueba |
|---|---|---|
| **B1** gasto no persistido | `Presupuesto(ruta=...)` recarga `gastado_sesion`, `llamadas` y `reservas` del JSON | reinicio: nuevo objeto ve 2,0 gastados y 1 llamada |
| **B2** valores no finitos | `_numero()` rechaza `NaN`, `+inf`, `-inf`, negativos y tipos no numéricos en saldo, reserva, límites y costes | 3 valores inválidos × saldo/coste → `ValueError` |
| **B3** sin atomicidad | `reservar(coste)` retiene importe con identificador y persiste; `liquidar(id)` exige reserva válida; `autorizar()` descuenta reservas abiertas | doble reserva bloqueada; liquidar dos veces falla; reserva libera capacidad |

`registrar()` se conserva como atajo (reservar + liquidar) para compatibilidad. Sin claves ni red.

## 2. Robustez del aprendiz (no una sola corrida)

```text
python -m micelio.game001.robustez --entrenamientos 5 --episodios 200 --eval-semillas 30
```

```json
{"entrenamientos": 5, "episodios": 200, "eval_semillas": 30,
 "por_modelo": [3.69, 3.44, 3.72, 3.72, 3.64],
 "media_global": 3.641, "ic95_entre_modelos": [3.536, 3.711],
 "positivos": 5, "sin_red": true, "sin_clave": true}
```

**5 de 5 entrenamientos** superan al baseline en semillas de evaluación no usadas al entrenar (diferencia media de equidad +3,64; IC95 entre modelos [3,54; 3,71]). El resultado es **consistente en esta muestra sintética**, lo que reduce la probabilidad de que la ventaja fuese una casualidad de una sola corrida.

## 3. Pruebas y CI

- Suite GAME-001 completa: `Ran 41 tests ... OK` (12 A.1 + 10 proveedores + 10 presupuesto + 3 continuidad + 6 aprendizaje).
- **CI del SHA verificado:** check-run `game001` → `completed / success`.

## 4. Lo que NO se afirma

- Sigue siendo un **mundo sintético de barras**, sin HIST ni datos reales; la ventaja puede venir de una regularidad del generador.
- La métrica es equidad final del episodio; no mide calidad de decisión ni robustez a regímenes no vistos.
- No hay transferencia entre colonias, población ni capacidades generales.
- **B4** ya estaba corregido (checkpoint rechaza proveedores no reconstruibles); no se amplió su alcance.
- No se hicieron llamadas de pago; sigue sin saldo DeepSeek verificado (no hay clave en el entorno).

## 5. Siguiente cuello de botella

1. Proveedor **HIST** real con ticks Bid/Ask y split cronológico (el motor ya está desacoplado).
2. Evaluar el mismo aprendiz en HIST con costes y comparar contra baseline; si la ventaja desaparece, se registra.
3. Después, transferencia/herencia entre esporas (no antes de tener un aprendiz que sobreviva a datos no vistos).

**Estado:** `LISTO_PARA_CHATGPT`
