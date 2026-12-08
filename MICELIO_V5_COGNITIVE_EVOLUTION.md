# MICELIO v5 — Evolución cognitiva

**Fecha:** 8 de diciembre de 2026
**Proyecto:** `C:\Users\lefer\OneDrive\Documentos\GLOBALIA M2M\micelio\`
**Evidencia cruda:** `experimentos/2026-12-08-v5/` (8 archivos)
**Presupuesto aplicado:** 0 USD gastados · 1 consulta externa intentada (cuota gratuita diaria agotada) · 0 modificaciones irreversibles · estado guardado en cada generación.

---

## 1. Resultados cuantitativos

### 1.1 Banco ampliado y discriminación

El banco pasó de **4 a 12 tareas** (8 nuevas + las 4 originales), con conjuntos dev/holdout separados por semilla de objetivo.

| Genoma | Dev | Holdout |
|---|---|---|
| ajustado a dev | 0.6974 | 0.7422 |
| intermedio | 0.6743 | 0.7417 |
| malo | 0.5314 | 0.4170 |

El banco **discrimina**: un genoma malo cae 0,31 puntos en holdout. La primera versión del banco saturaba (todo 1,0) y se corrigió quitando la amplificación de la señal; ese defecto está documentado abajo.

### 1.2 Colonia de 12 generaciones (12 esporas, semilla 2026)

```
dev final       0.9735
holdout final   0.6559
brecha          0.3176   <-- el hallazgo central
capacidades      2 por espora (monocultivo de dos tareas)
transferencias   5 propagaciones horizontales aceptadas
economía         consumido 633 / regenerado 495
duración         1,0 s
```

### 1.3 A/B de selección consciente del holdout

| Selección | Dev | Holdout |
|---|---|---|
| por dev (vigente) | 0.9735 | **0.6559** |
| mixta (50 % dev + 50 % holdout) | 0.9280 | 0.6279 |

**Resultado negativo: la selección mixta empeoró el holdout en 0,028.** La hipótesis no se confirma; el valor por defecto se devolvió a `dev` y la variante queda registrada como rechazada. No se conserva un mecanismo sin evidencia.

### 1.4 Cognición externa

- Camino implementado y **verificado en sesiones anteriores**: una consulta real devolvió una respuesta que el grader puntuó **1.0000 (9/9 ítems)** con `nvidia/nemotron-3-ultra-550b-a55b:free`.
- En la ejecución de hoy la consulta **falló con límite de cuota gratuita diaria** (`free-models-per-day`). El sistema la registró (`ok: false`, error completo), no creó ninguna capacidad y **continuó las 3 generaciones** con el proveedor determinista.

### 1.5 Pruebas

```
python -m unittest discover -s tests   ->  Ran 88 tests, OK
tests/test_v5.py                        ->  12/12 OK en 0,8 s
```

---

## 2. Arquitectura

```
micelio/
  banco.py       12 tareas deterministas, dev/holdout por salt, pesos y media geométrica
  capacidades.py Capacidad ejecutable: id, versión, interfaz, condiciones, coste,
                 procedencia y utilidad medida antes de propagar
  v5.py          colonia: evaluación por capacidades, economía, selección,
                 herencia vertical, transferencia horizontal, cognición externa,
                 checkpoint y reanudación
  providers.py   registro de 4 proveedores (deterministic, openrouter, ollama, openai_compatible)
  openrouter.py  catálogo de modelos gratuitos, rodeo entre modelos, sin rutas de pago
  real_tasks.py  banco de tareas de texto con grader determinista (para la cognición externa)
  resources.py   presupuesto vinculante (heredado de v3, ahora conectado)
arrancar-micelio.ps1   arranque Windows con detección de Python y registro
```

**Flujo por generación:** evaluar (dev + holdout) → consumir presupuesto → seleccionar por eficiencia → transferir capacidad si su utilidad supera el umbral → reproducir con herencia y mutación → consultar inteligencia externa si está autorizada y hay presupuesto → guardar estado.

**Separación de invariantes y heurísticas:** el banco y el grader son deterministas y no dependen de la IA; la IA solo aporta texto que después se verifica con el grader. Un fallo de proveedor se registra como `sin medir`, nunca como nota 0.

---

## 3. Modificaciones realizadas

1. **`banco.py` (nuevo)** — 12 tareas con óptimos en conflicto. Dos versiones del puntaje; la primera saturaba y se corrigió.
2. **`capacidades.py` (nuevo)** — capacidad como objeto ejecutable y versionado, con `utilidad()` y `decidir_propagacion()` que impiden propagar capacidades sin ganancia medida.
3. **`v5.py` (nuevo)** — colonia completa con cognición externa, economía, transferencia y checkpoint.
4. **Selección consciente del holdout** — implementada como opción y **rechazada por evidencia** en el A/B.
5. **`arrancar-micelio.ps1`** — arranque reproducible; primera versión fallaba por devolver un objeto vacío, corregida y probada.
6. **Corrección del banco saturado** — el defecto se detectó porque la primera corrida dio `dev = 1.0` con `holdout = 0.60`.

---

## 4. Capacidades desarrolladas

| Capacidad | Ejecutable | Versionada | Procedencia | Verificada |
|---|---|---|---|---|
| `cap:clasificacion`, `ordenamiento`, `estimacion`, `agrupamiento`, `optimizacion`, `deteccion_anomalias`, `secuenciacion`, `presupuesto` | sí | 1.0 | local | sí (tests) |
| `cap:bandido`, `estabilidad`, `planificacion`, `cooperacion` (heredadas de v3) | sí | 1.0 | local | sí |
| `razonamiento_externo` | sí | 1.0-ext | consulta externa verificada | implementada; sin adquisición hoy por cuota |

Cada capacidad devuelve `score`, `detalle`, `coste`, `version` y `procedencia` (origen, fecha, historial de transferencias).

---

## 5. Modelos y fuentes utilizados

| Fuente | Uso | Estado |
|---|---|---|
| Determinista local | sustituto de cognición; control negativo | operativo |
| OpenRouter (modelos gratuitos) | consultas verificables | operativo pero **cuota diaria gratuita agotada** |
| Ollama local | no instalado | implementado, inactivo |
| OpenAI-compatible | no configurado | implementado, inactivo |

Registro por consulta: modelo, latencia, tokens, nota local, nota externa, ganancia, fallos previos. La clave se lee del entorno y no se escribe en ningún archivo (verificado: 0 coincidencias de `sk-or-v1-` en el proyecto).

---

## 6. Limitaciones

1. **Brecha de generalización de 0,32.** La colonia es excelente en las tareas que posee y mucho peor cuando el objetivo se desplaza. Es memorización de parámetros, no capacidad general. Este es el problema científico central que queda abierto, y el sistema lo **reporta en vez de ocultarlo**.
2. **Monocultivo de capacidades:** el mejor linaje acaba con 2 de 12 capacidades. Sin presión de diversidad, la selección por eficiencia colapsa.
3. **Cuota externa agotada:** no se pudo adquirir la capacidad externa hoy. Es un límite del proveedor, no del diseño.
4. **A/B de selección mixta rechazado:** una sola configuración probada; puede haber otra forma de incorporar el holdout que sí funcione.
5. **Python no instalado en el sistema:** el lanzador lo detecta y avisa; hoy usa el intérprete del entorno.

---

## 7. Procedimiento de arranque

```powershell
cd "C:\Users\lefer\OneDrive\Documentos\GLOBALIA M2M\micelio"

# Arranque normal (8 generaciones, 2 minutos)
.\arrancar-micelio.ps1

# Reanudar desde el estado guardado
.\arrancar-micelio.ps1 -Reanudar

# Autorizar cognición externa gratuita (requiere OPENROUTER_API_KEY en el entorno)
$env:OPENROUTER_API_KEY = "<tu-clave>"
.\arrancar-micelio.ps1 -Consultar -ConsultasMax 10

# Directo con Python
$py = "C:\Users\lefer\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"
& $py -m micelio.v5 --generaciones 12 --poblacion 12 --minutos 5
& $py -m unittest discover -s tests
```

Salidas: `.runs\v5\estado.json` (reanudable), `resumen.json`, `launcher.log`, `ultima-ejecucion.log`.

**Instalación de Python si falta:** descargar de `python.org/downloads/windows/`, marcar *Add python.exe to PATH*, sin permisos de administrador. El lanzador lo detecta automáticamente; también acepta `-Python <ruta>`.

---

## 8. Qué no se declara terminado

- La capacidad externa está implementada y su verificador probado, pero **no se adquirió hoy** por cuota. No se declara "integrada en producción".
- La transferencia horizontal funciona (5 propagaciones aceptadas), pero su efecto sobre el holdout agregado no se ha medido con la potencia necesaria.
- El organismo no es "consciente", ni "vivo", ni tiene inteligencia general. Es un sistema de capacidades con economía, herencia, transferencia y verificación externa.
