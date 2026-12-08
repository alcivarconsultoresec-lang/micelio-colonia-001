# MICELIO — Informe de autonomía nocturna

**Ejecución:** noche del 8 de diciembre de 2026
**Repositorio local de desarrollo:** `C:\Users\lefer\OneDrive\Documentos\GLOBALIA M2M\micelio\` (repo Git propio, commit `d53a514`, tag `v5.0-noche`)
**Repositorio canónico remoto:** `github.com/alcivarconsultoresec-lang/micelio-colonia-001`
**Evidencia:** `experimentos/nocturnos/NOCHE-2026-12-08/`

> **Aviso de veracidad:** el trabajo está **versionado localmente y verificado con pruebas**, pero **no está publicado en GitHub**. El token disponible fue rechazado por GitHub («Invalid username or token»). Ver Objetivo 10 para el comando exacto de publicación.

---

## 1. Estado inicial

Al empezar la noche, MICELIO v5 existía como código dentro de la carpeta de GLOBALIA M2M, **sin repositorio Git propio, sin remoto y sin CI**. Tenía 88 pruebas y una colonia funcional, pero:

- no había forma de sobrevivir a un ejecutor efímero (estado solo en disco local);
- no existía descubrimiento del hábitat (se asumía el entorno);
- no había CI en GitHub, ni mecanismo de publicación;
- la cognición externa dependía de una cuota gratuita que ya estaba agotada.

## 2. Repositorios y ramas utilizados

| Repositorio | Rama | Estado |
|---|---|---|
| `micelio-colonia-001` (canónico, remoto) | `main` @ `cd56c00` | intacto, **no modificado** |
| Repo local nuevo en `micelio\` | `main` @ `d53a514` | **creado esta noche**, tag `v5.0-noche` |
| `micelio-universo`, `micelio-dashboard-`, `Arrakis` | `main` | solo lectura, respaldo en `recuperación` |
| `GLOBALIA-M2M` | `feat/boot-canonico-postgres` | **no modificado** (regla respetada) |

Se eligió `micelio-colonia-001` como canónico porque es el único con el bucle vivo, el historial de 2.539 commits y el workflow original. La rama `main` remota **no se tocó**: la publicación prevista era una rama nueva `v5-noche`.

## 3. Arquitectura encontrada

```
micelio/
  micelio/  (29 módulos Python)
    banco.py        12 tareas deterministas, dev/holdout por semilla
    capacidades.py  capacidades ejecutables, versionadas, con procedencia y utilidad medida
    v5.py           colonia: economía, herencia, transferencia, cognición, checkpoint
    autorecursivo.py bucle OBSERVAR→…→CONSERVAR/REVERTIR con memoria
    arquitectura.py autoobservación del código con ast
    organos.py      órganos con masa crítica y función ejecutable
    habitat.py      (nuevo) descubrimiento del entorno
    continuidad.py  (nuevo) paquetes de estado portables
    providers.py / openrouter.py / real_tasks.py / persistence.py / resources.py …
  tests/  (11 módulos, 97 pruebas)
  .github/workflows/micelio-ci.yml   (nuevo) CI sin red
  arrancar-micelio.ps1               arranque Windows
```

## 4. Cambios implementados esta noche

1. **Repositorio Git propio** para MICELIO (80 archivos, `.gitignore` con exclusión de secretos y artefactos; experimentos versionados).
2. **`micelio/habitat.py`** — mide CPU, memoria, disco, escritura real, red real y proveedores disponibles; calcula presupuesto y viabilidad; `vigilar()` detecta cuándo el entorno deja de servir.
3. **`micelio/continuidad.py`** — paquete JSON autodescriptivo con hash SHA-256 del estado, exportación, importación verificada, reanudación y archivo histórico.
4. **`.github/workflows/micelio-ci.yml`** — CI en `ubuntu-latest`: suite completa, descubrimiento de hábitat, colonia, bucle autorrecursivo, paquete de continuidad y publicación de artefactos.
5. **`tests/test_habitat.py`** — 9 pruebas nuevas (97 en total).

## 5. Nuevas capacidades

| Capacidad | Verificación |
|---|---|
| Descubrimiento del hábitat | medido en esta máquina: red sí, escritura sí, proveedores `[deterministic]`, presupuesto 12×12 |
| Selección adaptada al hábitat | pruebas: sin red desactiva consultas; sin escritura detiene la colonia |
| Vigilancia de degradación | pruebas: detecta pérdida de red y de proveedores |
| Continuidad entre ejecutores | paquete exportado en generación 12, hash `194dd47132fc…`, 28 KB, importación verificada |
| Rechazo de paquete corrupto | prueba: hash manipulado → importación rechazada |

## 6. Infraestructura externa descubierta

| Recurso | Estado | Condición de uso |
|---|---|---|
| GitHub Actions | disponible para el repo | cuota gratuita; sin secretos necesarios (suite no usa red) |
| OpenRouter (modelos gratuitos) | **cuota diaria agotada** | 0 USD gastados; límite `free-models-per-day` |
| Ollama local | no instalado | descartado por la orden (no depender del PC) |
| Python del entorno | disponible | 3.12; el sistema no lo tiene instalado |

## 7. Servicios y modelos conectados

- **OpenRouter**: integración completa (catálogo de 13 modelos gratuitos, rodeo entre modelos, reintento en 429, registro de modelo/latencia/tokens/nota). Verificada en sesiones previas con una respuesta real puntuada **1.0000 (9/9)** por `nvidia/nemotron-3-ultra-550b-a55b:free`.
- **Proveedor determinista**: siempre disponible, coste 0. Es el que sostiene la colonia cuando no hay red o cuota.
- En esta noche: **0 llamadas externas consumidas** (cuota agotada de antemano). No se gastó dinero.

## 8. Workflows ejecutados

- **Local (verificado):** suite completa `97 tests OK`; colonia 12 generaciones; bucle autorrecursivo 3 rondas; exportación de continuidad.
- **GitHub Actions:** workflow **creado y versionado localmente, no ejecutado** porque no se pudo publicar la rama (ver Objetivo 10). No se declara ejecutado.

## 9. Resultados de pruebas

```
python -m unittest discover -s tests   ->  Ran 97 tests, OK
tests/test_habitat.py                  ->   9/9 OK (0,94 s)
tests/test_v5.py                       ->  12/12 OK
tests/test_autorecursivo.py            ->  13/13 OK
```

## 10. Resultados cuantitativos

### Colonia v5 (12 generaciones, 10 esporas, semilla 2026)

| Métrica | Valor |
|---|---|
| Mejor dev | **0.9663** |
| Mejor holdout | **0.5460** |
| **Brecha de generalización** | **0.4203** |
| Capacidades del mejor | 2 de 12 (`estabilidad`, `presupuesto`) |
| Transferencias horizontales aceptadas | 4 |
| Recursos consumidos / regenerados | 767 / 630 |
| Duración | 1,91 s |

**Lectura honesta:** la colonia mejora en el conjunto con el que se optimiza y **pierde en el conjunto desplazado**. Es memorización de parámetros, no capacidad general. Es el problema científico abierto y el sistema lo reporta en cada generación (`brecha_generalizacion`), en lugar de ocultarlo.

### Bucle autorrecursivo (3 rondas, 12 esporas)

| Métrica | Valor |
|---|---|
| Holdout línea base | 0.785944 |
| Holdout vigente | **0.796548** |
| Delta conservado | **+0.010604** |
| Variantes conservadas / revertidas | 2 / 4 |
| Órganos operativos | 2 de 3 |

### Continuidad

| Métrica | Valor |
|---|---|
| Generación empaquetada | 12 |
| Hash del estado | `194dd47132fc6cfe1251dad6592a022e8f2cee635f1f898de7c98ddd332b9602` |
| Tamaño del paquete | 28.086 bytes |

## 11. Problemas y soluciones

| Problema | Solución aplicada |
|---|---|
| `git push` fallaba con `sh.exe: couldn't create signal pipe` | se desactivó el credential helper en la invocación |
| Token rechazado por GitHub | no hay solución local posible: **bloqueo externo** (ver §12) |
| `Select-Object -First` mataba el proceso de la colonia a mitad | ejecución redirigida a archivo y lectura posterior |
| Banco saturado (dev = 1.0) en versión previa | corrección documentada; ahora dev 0.97 y holdout 0.55 |
| API de GitHub inaccesible por TLS desde PowerShell | no fue necesario: `git ls-remote` funciona; el fallo real es de credencial |

## 12. Funcionalidades no terminadas

1. **Publicación en GitHub (Objetivo 10, parcialmente bloqueado).** El token presente (`GH_TOKEN`, 40 caracteres) fue **rechazado** por GitHub: `remote: Invalid username or token`. Sin credencial válida no hay push ni ejecución de Actions. Todo está preparado para publicarse con un solo comando (ver §14).
2. **Workflow no ejecutado** en GitHub por la misma causa. Está escrito, versionado y validado sintácticamente, pero **no se declara ejecutado**.
3. **Brecha de generalización de 0,42.** No resuelta. Es el objetivo técnico principal pendiente.
4. **Monocultivo de capacidades** (2 de 12 por espora). Requiere presión de diversidad medida en holdout.
5. **Cognición externa sin adquisición hoy** por cuota gratuita agotada.

## 13. Estado de autonomía

| Objetivo | Estado | Evidencia |
|---|---|---|
| 1. Verificar y proteger repositorio | **cumplido** | repo propio, commit `d53a514`, tag, `main` remoto intacto |
| 2. Independencia del PC | **implementado, no verificado en remoto** | workflow CI + hábitat; falta push |
| 3. Descubrimiento del hábitat | **cumplido** | `habitat.py` + 5 pruebas + medición real |
| 4. Persistencia y continuidad | **cumplido** | `continuidad.py` + 4 pruebas + paquete gen 12 |
| 5. Integración cognitiva | **implementada, con bloqueo de cuota** | cadena de proveedores + registro; sin llamadas hoy |
| 6. Evolución de capacidades | **parcial** | herencia y 4 transferencias verificadas; utilidad medida; falta diversidad |
| 7. Autoorganización y economía | **cumplido** | economía vinculante (767 consumidos), órganos, selección |
| 8. Autorrecursividad real | **cumplido** | +0.0106 en holdout con 2 mecanismos conservados |
| 9. Ejecución y validación automáticas | **parcial** | 97 pruebas locales; CI escrito, no ejecutado |
| 10. Documentación y auditoría en GitHub | **bloqueado** | todo listo y verificado en local; push rechazado |

## 14. Instrucciones de continuidad

**Para publicar (cuando haya un token válido):**

```powershell
cd "C:\Users\lefer\OneDrive\Documentos\GLOBALIA M2M\micelio"
$env:GH_TOKEN = "<token-válido>"
$basic = [Convert]::ToBase64String([Text.Encoding]::ASCII.GetBytes("x-access-token:$env:GH_TOKEN"))
git -c credential.helper= -c "http.https://github.com/.extraheader=Authorization: Basic $basic" `
    push origin HEAD:refs/heads/v5-noche
```

Eso publica la rama `v5-noche` (no toca `main`) y dispara `MICELIO CI`. Los artefactos quedan en la pestaña Actions de cada ejecución.

**Para reanudar la colonia:**

```powershell
.\arrancar-micelio.ps1 -Reanudar
$py = "C:\Users\lefer\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"
& $py -m micelio.v5 --reanudar --generaciones 12
& $py -m micelio.autorecursivo --rondas 3 --salida .runs/auto
```

**Para importar el estado empaquetado:**

```python
from micelio import continuidad
continuidad.importar("experimentos/nocturnos/NOCHE-2026-12-08/continuidad.json", ".runs/v5/estado.json")
```

**Bundle de respaldo** (si el push sigue bloqueado): `micelio-v5-noche.bundle` en la raíz del repo. Se restaura con `git clone micelio-v5-noche.bundle micelio`.
