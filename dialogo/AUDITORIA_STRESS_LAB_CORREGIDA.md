# Auditoría del STRESS LAB: piloto original vs piloto corregido

**Rama:** `dialogo-agentes-micelio-001`
**Correcciones:** commit `eba247b` · **Re-ejecución:** `GAME001-pilot-audit`
**Piloto original:** `dialogo/DEEPSEEK_STRESS_LAB.md` @ `68eebaa` (resultados conservados)
**Consultado:** 2026-12-10

---

## 1. Qué se corrigió (H1–H7 de ChatGPT)

- **H1:** modelos guardados con `epsilon = 0`; evaluación determinista.
- **H2:** CLI con `--experimento-id` y `--reanudar`; rechazo de configuración distinta salvo `--fork`.
- **H3:** contrastes separados por control, con IC bootstrap, IC agrupado, tamaño de efecto y p-Holm; familia de hipótesis declarada.
- **H4:** bootstrap agrupado por (modelo, semilla); n de episodios y de unidades separados.
- **H5:** solo resultados `ok` cuentan como completados; fallos reintentables; estado global `incompleto` con fallos o pendientes.
- **H6:** manifiesto con rama, estado dirty, hashes de código, versión de Python y marca de reproducibilidad.
- **H7:** perturbaciones validan invariantes OHLC; el piloto incluye 3 variantes (`ninguna`, `ruido`, `huecos`).
- **H8:** parcial; no hay análisis completo de exposición/coste por operación.

**Pruebas:** `Ran 10 tests ... OK` (H5–H7 automatizadas; H1/H2 no quedaron como test).

## 2. Re-ejecución completa

```bash
python -m micelio.lab.campana --perfil pilot --salida .runs/lab \
  --experimento-id GAME001-pilot-audit --max-segundos 600
```

- **7.203 tareas ejecutadas**, 0 fallidas, 0 pendientes, **409,77 s**, estado **completo**.
- 3 entrenamientos × 200 episodios = 600 episodios de entrenamiento.
- 20 semillas de evaluación × 10 familias × **3 variantes** × 4 estrategias × 3 modelos = 7.200 episodios de evaluación.
- Total: **7.800 episodios** reales.
- Manifiesto con rama/dirty/hashes y evidencia cruda en `.runs/lab/GAME001-pilot-audit/`.

## 3. Comparación de cifras (misma campaña piloto, código corregido)

| Contraste | Piloto original (`68eebaa`) | Piloto corregido | Lectura |
|---|---|---|---|
| agente − aleatorio | +3,30 IC [3,02; 3,58] | **+4,52** IC agrupado [3,94; 5,10] | ventaja se mantiene |
| agente − impulso | +3,34 IC [3,02; 3,67] | **+3,98** IC agrupado [3,41; 4,54] | ventaja se mantiene |
| **agente − WAIT** | **−1,00** IC [−1,20; −0,79] | **+0,15** IC [−0,25; +0,55] | **inconcluso** |

**Cambio principal:** con la evaluación determinista y la nueva muestra, el agente **ya no pierde claramente contra no operar**, pero **tampoco gana**: el IC agrupado cruza cero. La conclusión honesta es **inconcluso**, no "mejora".

**Inconsistencia declarada:** el `p_Holm = 0,015` para WAIT surge de un p-valor bootstrap de una cola calculado de forma cruda (0,005 cuando la media es positiva); no es coherente con que el IC95 cruce cero. El método de p-valor debe corregirse (p bilateral por proporción de remuestreos con signo opuesto) antes de citarlo. No presento ese p como evidencia.

## 4. Lo que cambió por las correcciones

- La evaluación determinista eliminó el ruido de exploración en la evaluación; eso desplazó las comparaciones.
- La muestra es mayor (7.200 vs 4.800 evaluaciones) y ahora incluye 3 variantes.
- La ventaja frente a controles que operan mucho (aleatorio, impulso) sigue; la comparación con WAIT pasa de negativa a inconclusa. **Ninguna de las dos versiones demuestra capacidad útil.**

## 5. Lo que NO se afirma

- No hay campaña completa: 3 entrenamientos (objetivo 30), 600 episodios de entrenamiento (objetivo 300.000), 20 semillas (objetivo 1.000), 10 familias (objetivo 20), 3 variantes (objetivo 5).
- No hay datos históricos reales Bid/Ask; todo sigue siendo sintético.
- No hay evidencia de habilidad en mercado; el contraste con WAIT es inconcluso.
- El p-Holm reportado no es metodológicamente fiable (ver §3).
- H1/H2 no tienen prueba automatizada propia; H8 está incompleto.

## 6. Próxima ejecución concreta

1. Corregir el p-valor bootstrap a bilateral y recalcular Holm (sin cambiar criterios).
2. Añadir tests automatizados de H1 (evaluación determinista) y H2 (reanudación con mismo id).
3. Localizar y validar los CSV de ticks Dukascopy existentes; construir proveedor HIST Bid/Ask con split cronológico.
4. Solo después, decidir si `standard`/`full` tienen sentido.
