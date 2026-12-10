# Hábitats de MICELIO: inventario verificable

**Fecha de verificación:** 2026-12-10 (America/Santiago)
**Alcance:** `docs/HABITATS.md` y `micelio/habitat/recursos.py`
**Regla del documento:** nada se afirma sin fuente o medición. Lo que no se
comprobó se marca como supuesto.

## Cómo se marca la evidencia

- **[V]** Verificado: dato copiado de documentación oficial consultada el
  2026-12-10 (con URL en la sección de fuentes) o medición ejecutada en esta
  máquina con el comando indicado.
- **[S]** Supuesto: no comprobado. Se declara para que no se confunda con un
  hecho.

**Lo que NO se hizo:** no se creó ninguna cuenta, no se usó ninguna clave, no
se contrató ningún servicio y **no se ejecutó MICELIO en GitHub Actions,
GitHub Pages ni Vercel durante esta sesión**. De esos tres hábitats se
verificaron los límites publicados, no el funcionamiento real. El estado del
CI remoto tampoco se consultó.

## Resumen

| Hábitat | ¿Ejecuta Python? | Persistencia | Límite duro principal | Coste | Uso recomendado |
|---|---|---|---|---|---|
| GitHub Actions · ubuntu-latest | Sí | Rama `estado` o artefactos (no hay disco persistente) | 6 h por trabajo; 12 USD/mes de cómputo en repos privados | 0 USD en repos públicos | Cron y trabajos de hasta 6 h |
| GitHub Pages | No: solo estático | Ninguna (solo archivos versionados) | 1 GB de sitio y 100 GB/mes de banda suave | 0 USD en repos públicos | Publicar el observatorio HTML |
| Vercel · Hobby | Sí, Functions | Blob de 1 GB o almacén externo | 300 s por invocación y cuota mensual que pausa el equipo | 0 USD; no se puede pagar de más | Endpoint HTTP y funciones cortas |
| Local · Windows | Sí | Disco local real | 4 CPU y la máquina encendida | 0 USD marginales | Desarrollo, pruebas y trabajos largos |

## 1. GitHub Actions (runner Ubuntu)

### Procesamiento [V]

- Runner Linux x64 efímero por trabajo. En repositorios **públicos**: 4 vCPU,
  16 GB de RAM y 14 GB de SSD. En **privados**: 2 vCPU, 8 GB de RAM y 14 GB
  de SSD. Fuente: GitHub Docs, *GitHub-hosted runners* (consultado 2026-12-10).
- Python 3.12 se instala con `actions/setup-python`, como ya hace este
  repositorio.
- El repositorio ya ejecuta así: `.github/workflows/habitat.yml` usa
  `ubuntu-latest`, `timeout-minutes: 40`, Python 3.12 y un cron cada 4 horas
  ([V] lectura local del archivo, 2026-12-10). `.github/workflows/micelio-ci.yml`
  usa `ubuntu-latest`, Python 3.12 y `timeout-minutes: 20`.
- Límite duro: **6 horas por trabajo** y **35 días por workflow** [V].

### Almacenamiento y persistencia

- El disco del runner (14 GB SSD) es efímero: se borra al terminar el trabajo.
- Artefactos: **500 MB incluidos** en el plan Free, con retención configurable.
  Este repo sube artefactos con `retention-days: 14` [V, lectura de
  `micelio-ci.yml`].
- Caché: **10 GB por repositorio** [V].
- Persistencia real: el flujo `habitat.yml` clona la rama `estado`, copia la
  evidencia, hace commit y publica con `--force-with-lease` [V, lectura del
  archivo]. Es persistencia remota por git, no un disco: dos trabajos
  concurrentes que escriban `estado` pueden pisarse. El flujo mitiga con
  `concurrency`, no con una transacción.

### Límites [V]

| Límite | Valor |
|---|---|
| Duración máxima por trabajo | 360 min (6 h) |
| Duración máxima por workflow | 35 días |
| Concurrencia en plan Free | 20 trabajos |
| Artefactos incluidos (Free) | 500 MB |
| Caché por repositorio | 10 GB |
| Runners estándar en repos públicos | gratis e ilimitados |
| Cómputo incluido en privados (Free) | 12 USD/mes; después 0,006 USD/min Linux |

### Coste [V]

- **Repositorio público: 0 USD.** Los runners estándar son gratis e
  ilimitados [V]. La página del repositorio remoto responde sin sesión
  (consulta 2026-12-10), consistente con un repositorio público; no se
  consultó la visibilidad por API [S].
- **Repositorio privado:** el plan Free incluye **12 USD/mes de cómputo**
  (equivalentes a ~2.000 min Linux a 0,006 USD/min, según la propia
  documentación) y luego cobra 0,006 USD/min Linux. Sin método de pago, el
  uso se bloquea al agotar lo incluido [V].
- Ojo: GitHub expresa ahora el uso incluido como **importe en dólares**, no
  como un número fijo de minutos [V]. Comparar con la tabla vieja de "2.000
  minutos" solo vale como equivalencia.

### Supuestos [S]

- Que la suite completa y los experimentos de MICELIO pasan hoy en el CI
  remoto: no se ejecutó el CI ni se consultó su estado.
- Que el repositorio es público: la evidencia es la página accesible sin
  sesión, no una consulta a la API de visibilidad.

## 2. GitHub Pages (sitio estático)

### Procesamiento [V]

- Es un servicio de **hosting de sitios estáticos**: recibe HTML, CSS y
  JavaScript y los publica. **No ejecuta Python ni código de servidor.**
  Fuente: GitHub Docs, *What is GitHub Pages?* (consultado 2026-12-10).

### Almacenamiento y persistencia

- Sitio publicado: **máximo 1 GB**. Repositorio fuente: límite **recomendado**
  de 1 GB [V].
- No hay estado de aplicación ni base de datos. Cada publicación reemplaza el
  sitio; lo único que persiste es el contenido del repositorio.

### Límites [V]

| Límite | Valor |
|---|---|
| Tamaño del sitio publicado | 1 GB |
| Banda | 100 GB/mes (límite **suave**) |
| Builds | 10/hora (límite **suave**; no aplica con workflow propio de Actions) |
| Timeout de despliegue | 10 min |
| Sitios de usuario/organización | 1 por cuenta |

### Coste [V]

- **Repositorio público con GitHub Free: 0 USD.** En repositorios privados
  Pages requiere plan Pro, Team o Enterprise [V].

### Supuestos [S]

- Que este repositorio no tiene Pages activado: no hay workflow de Pages en
  `.github/workflows` y no se consultó la configuración del repositorio en
  GitHub.
- Que Pages sirve HTTPS y admite dominio propio: es su comportamiento
  habitual, pero no se verificó en esta sesión.

## 3. Vercel (plan Hobby)

### Procesamiento [V]

- Vercel Functions con Fluid compute: **1 vCPU y 2 GB** de memoria por
  invocación, **300 s (5 min)** de duración máxima en Hobby [V].
- Cuota mensual de Hobby: **4 CPU-horas** de CPU activa, **360 GB-horas** de
  memoria aprovisionada y **1.000.000** de invocaciones [V].
- Build: **45 min** máximo y **1 build concurrente** en Hobby [V].

### Almacenamiento y persistencia

- El sistema de archivos es de **solo lectura**, con `/tmp` escribible de hasta
  **500 MB** por instancia. Ese `/tmp` no persiste al parar la instancia [V].
- Bundle de función Python: hasta **500 MB** sin comprimir [V].
- Blob: **1 GB/mes** incluido. Almacenamiento de deployments: **10 GB**.
  Logs de runtime: **1 hora** en Hobby [V].
- Para estado duradero hay que usar Blob o un almacén externo; no hay disco
  POSIX persistente. Eso exige integrarlo en el código y **no se probó aquí**
  [S].

### Límites [V]

| Límite | Valor en Hobby |
|---|---|
| Duración por invocación | 300 s |
| Memoria / CPU por invocación | 2 GB / 1 vCPU |
| Transferencia | 100 GB/mes |
| Peticiones CDN | 1.000.000/mes |
| CPU activa incluida | 4 h/mes |
| Invocaciones incluidas | 1.000.000/mes |
| Deployments | 100/día y 100 builds/hora |
| Build | 45 min, 1 concurrente |
| Proyectos | 200 |
| Subida estática por CLI | 100 MB |
| Cuerpo de petición | 4,5 MB |
| Cron jobs por proyecto | 100 |

### Coste [V]

- **0 USD/mes (Hobby).**
- Hobby **no permite comprar uso adicional**: al exceder una cuota el equipo se
  pausa y, en general, hay que esperar 30 días. La guía de uso razonable
  prohíbe eludir los límites [V].

### Supuestos [S]

- Que MICELIO cabe en una función Python de 500 MB y arranca por petición: no
  se desplegó.
- Que 4 CPU-h y 360 GB-h alcanzan para el uso previsto: no se midió el
  consumo real.

## 4. Local / Windows (esta máquina)

### Procesamiento [V]

- Python **3.12.14** (CPython) y **4 CPU lógicas** (`sys.version`,
  `os.cpu_count()`, 2026-12-10).
- Windows **10.0.19045** (`platform.platform()`, 2026-12-10).
- Sin límite de tiempo ni de CPU impuesto por una plataforma; el techo es el
  hardware y la disponibilidad de la máquina.

### Almacenamiento y persistencia [V]

- Disco local: **697,4 GB totales** y **559,8 GB libres** en el directorio del
  repo (`shutil.disk_usage`, 2026-12-10).
- Persistencia real entre ejecuciones. Riesgo: la máquina puede apagarse y la
  carpeta está dentro de OneDrive (sincronización, que no es una copia de
  seguridad verificada) [S].

### Límites

- 4 CPU lógicas. La RAM instalada **no se midió**: la consulta CIM fue
  rechazada por el sandbox [S].
- Sin cuotas de plataforma. El límite real es la disponibilidad de la máquina
  y la energía.

### Coste

- **0 USD marginales**: hardware y electricidad ya asumidos. El consumo
  eléctrico no se midió [S].

### Supuestos [S]

- Que el Programador de tareas de Windows puede ejecutar MICELIO de forma
  fiable: no se probó.
- Que la máquina está encendida y conectada cuando se necesita.

## 5. Cómo decide `micelio/habitat/recursos.py`

`HABITATS` es un `dict` con cuatro claves (`github_actions`, `github_pages`,
`vercel_hobby`, `local_windows`). Cada entrada declara procesamiento,
almacenamiento, persistencia, límites, coste, datos verificados, supuestos y
una subsección `seleccion` con la capacidad y las preferencias.

`elegir(mision)` acepta estas claves (todas opcionales):

| Clave | Tipo | Significado |
|---|---|---|
| `persistencia` | bool | El estado debe sobrevivir entre ejecuciones |
| `cpu` | bool, str o número | `"baja"` (≤ 5 min), `"media"` (≤ 60 min), `"alta"` (> 60 min) o minutos |
| `duracion_min` | número | Duración estimada; manda sobre la clase de `cpu` |
| `red` | bool o str | Necesita red de salida (`"salida"`/`"ambas"`) o no |
| `estatico` | bool | La misión es publicar contenido estático |
| `http` | bool | Necesita un endpoint HTTP público |
| `nota` | str | Texto libre que se conserva en la salida |

El algoritmo descarta primero lo que **no puede** cumplir (sin ejecución de
código para una misión con CPU o persistencia, máximo de minutos insuficiente,
sin persistencia, sin endpoint HTTP) y después puntúa lo que sí puede. Los
puntos son **preferencias declaradas en la tabla**, no mediciones. En empate
gana el `orden` menor. Si nada cumple, devuelve `habitat: None` y lo explica;
no inventa una alternativa.

Ejemplos verificados ejecutando `elegir` en esta sesión (cuatro de ellos,
además, con `doctest`):

| Misión | Hábitat elegido | Motivo resumido |
|---|---|---|
| `{}` | `local_windows` | Sin requisitos: coste y simplicidad |
| `{"persistencia": True}` | `local_windows` | Único con persistencia real en disco |
| `{"cpu": "alta", "red": True}` | `github_actions` | 6 h por trabajo y red, sin depender de la máquina |
| `{"estatico": True}` | `github_pages` | Hosting estático sin coste |
| `{"http": True, "cpu": 2}` | `vercel_hobby` | Único con endpoint HTTP gestionado |
| `{"cpu": 400}` | `local_windows` | Excede las 6 h de Actions y los 5 min de Vercel |
| `{"http": True, "cpu": 400}` | `None` | Ningún hábitat cumple; no se evade la cuota |

## 6. Comando de prueba y salida real

Entorno: `PYTHONPATH` = raíz del repositorio; intérprete
`C:\Users\lefer\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe`.
En esta consola hizo falta fijar UTF-8 para ver los acentos
(`[Console]::OutputEncoding` y `PYTHONIOENCODING=utf-8`); sin eso, Windows
muestra caracteres corruptos, pero los datos son los mismos.

```powershell
$env:PYTHONPATH = "C:\Users\lefer\OneDrive\Documentos\GLOBALIA M2M\micelio"
& "C:\Users\lefer\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe" `
  -c "from micelio.habitat import recursos; print(recursos.elegir({'persistencia': True}))"
```

Salida literal (una sola línea; se conserva tal cual para que se pueda
comparar):

```text
{'habitat': 'local_windows', 'nombre': 'Local · Windows (esta máquina)', 'justificacion': 'Es el único hábitat con persistencia real en disco y sin cuotas de plataforma. Sirve para desarrollo, pruebas y trabajos largos o interactivos. No es remoto: si la máquina se apaga, la misión se detiene. Cumple: persistencia real en disco. Advertencia: Depende de esta máquina encendida y conectada; no hay alta disponibilidad ni ejecución programada verificada (el Programador de tareas de Windows no se probó).', 'cumple': ['persistencia real en disco'], 'alternativas': [{'habitat': 'github_actions', 'nombre': 'GitHub Actions · runner ubuntu-latest', 'puntos': 2, 'nota': 'El runner es efímero y las cuotas aplican; el repositorio debe ser público para que los runners sean gratis. No se comprobó aquí que la suite completa de MICELIO pase hoy en el CI remoto.'}, {'habitat': 'vercel_hobby', 'nombre': 'Vercel · plan Hobby (Functions)', 'puntos': 1, 'nota': 'Hobby se pausa al exceder la cuota y no se puede pagar por más uso; el estado necesita Blob o un almacén externo. No se desplegó MICELIO en Vercel: se verificaron límites, no funcionamiento.'}], 'descartados': [{'habitat': 'github_pages', 'nombre': 'GitHub Pages · sitio estático', 'motivo': 'solo publica archivos estáticos: no ejecuta Python ni guarda estado'}], 'fecha_verificacion': '2026-12-10', 'mision': {'persistencia': True, 'cpu': None, 'minutos': None, 'red': False, 'estatico': False, 'http': False, 'nota': None}}
```

Lectura de la salida:

- `habitat = local_windows`: es el único con persistencia real en disco.
- Alternativas: `github_actions` (2 puntos, persistencia vía rama `estado`) y
  `vercel_hobby` (1 punto, persistencia vía Blob).
- `github_pages` queda descartado: no ejecuta Python ni guarda estado.

Resultado: **OK** (`exit=0`). Doctests de la función: **4 passed, 0 failed**.

## 7. Cuotas: lo que este inventario no hace

- No crea cuentas ni usa claves.
- No reparte trabajo entre cuentas para multiplicar cuotas.
- No fragmenta jobs ni peticiones para saltarse topes.
- No oculta el consumo ni el exceso.
- No propone túneles, proxies ni servicios pagos para "sortear" límites.

Si una misión excede todos los hábitats, `elegir` devuelve `None` y este
documento dice que hay que reducir el requisito o elegir otro proveedor. Los
topes cambian: la fecha de verificación está arriba y cada hábitat cita su
fuente para poder repetir la consulta.

## 8. Fuentes consultadas el 2026-12-10

GitHub:

- GitHub Actions billing: <https://docs.github.com/en/billing/concepts/product-billing/github-actions>
- Actions limits: <https://docs.github.com/en/actions/reference/limits>
- GitHub-hosted runners: <https://docs.github.com/en/actions/reference/runners/github-hosted-runners>
- GitHub Pages limits: <https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits>
- What is GitHub Pages: <https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages>

Vercel:

- Plan Hobby (actualizado 2026-11-12): <https://vercel.com/docs/plans/hobby>
- Precios (Hobby 0 USD): <https://vercel.com/pricing>
- Limits (actualizado 2026-09-16): <https://vercel.com/docs/limits>
- Functions limits (actualizado 2026-08-24): <https://vercel.com/docs/functions/limitations>
- Runtimes y sistema de archivos (actualizado 2026-08-12): <https://vercel.com/docs/functions/runtimes>
- Fair use (actualizado 2026-11-12): <https://vercel.com/docs/limits/fair-use-guidelines>

Local:

- `python -c "import sys, platform, os, shutil; ..."` con el intérprete del
  entorno DSH (salida en la sección 4).
- Lectura de `.github/workflows/habitat.yml` y `.github/workflows/micelio-ci.yml`.

## 9. Registro de verificación (incluye lo que falló)

1. `python` no estaba en el `PATH` de esta consola; se usó el intérprete
   absoluto indicado en el encargo. No es un fallo del código.
2. El import inicial de `recursos` falló porque el módulo no existía
   (`ImportError`); era el estado esperado antes de crearlo.
3. Tras implementarlo, el import y `elegir({"persistencia": True})` devolvieron
   `exit=0`.
4. `python -m doctest micelio/habitat/recursos.py` devolvió `4 passed and 0
   failed`.
5. La primera ejecución mostró acentos corruptos por la página de códigos de la
   consola; con UTF-8 se ve correctamente. Es un problema de visualización, no
   de datos.
6. La RAM no se pudo medir: la consulta CIM fue rechazada por el sandbox.
7. No se verificó el CI remoto, ni el despliegue en Pages/Vercel, ni que la
   suite completa pase en Ubuntu. Esas casillas quedan como supuestos.
