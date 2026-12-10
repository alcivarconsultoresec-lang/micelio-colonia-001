# MICELIO — Estado actual e intenciones para auditoría externa

**Fecha:** 2026-12-10 · **Rama auditada:** `habitat-v1` @ `9bb5124` · **Repositorio:** `alcivarconsultoresec-lang/micelio-colonia-001`

Este documento está escrito para que un auditor externo pueda **verificar o refutar** cada afirmación. No pide confianza: indica dónde está la evidencia, qué se probó, qué falló y qué queda pendiente. Las afirmaciones sin artefacto se marcan como no demostradas.

---

## 1. Qué es MICELIO (y qué no es)

**Es** un ecosistema experimental de colonias de software. Las colonias construyen herramientas ejecutables, las transfieren, las componen, las evolucionan por selección medida y conservan lo aprendido en un registro versionado. Hay un hábitat (capa de ejecución), un coordinador (CHRONOS), un registro de capacidades y un observador.

**No es** una IA general, ni un producto comercial, ni un bot de trading. No tiene usuarios. No opera con dinero real. Toda la ejecución es local o en GitHub Actions con coste 0.

---

## 2. Arquitectura verificable

| Capa | Módulo | Qué hace |
|---|---|---|
| Núcleo | `micelio/habitat/nucleo.py` | identidad de colonias, memoria, recursos, eventos, checkpoints |
| Aislamiento | `micelio/habitat/sandbox.py` | ejecución de artefactos en subproceso con lista blanca |
| Herramientas | `micelio/habitat/manifiesto.py` | contrato, hash, pruebas, procedencia, permisos |
| Composición | `micelio/habitat/programador.py` | síntesis y verificación de pipelines |
| Coordinación | `micelio/habitat/chronos.py` | diario, replay, lease, vencimiento, supervisión, subasta |
| Acumulación | `micelio/habitat/acumulacion.py` | registro de capacidades y convergencia |
| Hábitats | `micelio/habitat/recursos.py` | inventario y selección de entorno |
| Organismo | `micelio/organismo/` | colonias especializadas, analogías, macro, sintético |
| Observatorio | `micelio/habitat/observatorio.py` + Pages | HTML generado desde el estado real |

Evidencia publicada en la rama `estado`; código y pruebas en `habitat-v1`.

---

## 3. Qué está demostrado (con artefacto)

| Afirmación | Evidencia | Veredicto |
|---|---|---|
| Recuperación de misión interrumpida sin repetir pasos | `tests/test_chronos_resiliencia.py`: 7/7 OK; persistencia con proceso nuevo | **demostrado** |
| Transferencia funcional entre colonias (ejecuta y verifica en destino) | `habitat/adquisicion`, experimentos de habitat | **demostrado** |
| Convergencia declarada con rechazo correcto | `EXP-ACUMULACION` en rama `estado`; prueba con 3 semillas | **demostrado** |
| Composición aporta con señales independientes | `micelio/organismo/sintetico.py`: 82,6 % vs 72,9–74,3 % individuales | **demostrado en sintético** |
| Publicación íntegra y verificada | `--force-with-lease` + comparación HEAD remoto | **demostrado** |
| Momentum de precio predice dirección en muestra larga | `EXP-MACRO`: cacao 57,0 % (p=0,0009); cobre 61,5 % (n=249) | **parcial: sin costes ni reservado** |

## 4. Qué está refutado (resultados negativos conservados)

| Hipótesis | Resultado | Artefacto |
|---|---|---|
| Cooperación mejora en cacao/cobre | compuesta 47,1 % vs simple 52,9 %; azar 52,5 %; p>0,05 | `EXP-COOPERACION-20261210T141053Z` |
| Representación rica mejora la analogía | rica 50,8 % vs simple 52,9 % (McNemar p=0,70) | mismo experimento |
| Macro (USD/Brent/BRL) aporta información independiente | macro 51–52,6 %; compuesta = precio | `EXP-MACRO-20261210T173137Z` |
| Scalping de 60 s rentable tras costes | walk-forward negativo (−107,9 / −250,5 pips) | `EXP-APRENDIZAJE` en trading |
| Bot de trading como vía | descartado por directiva | `docs/DIRECTIVA_APLICADA_MERCADOS.md` |

## 5. Fallos propios registrados (no ocultos)

1. Semilla no determinista por `hash()`: causó el fallo de la corrida programada; corregida con `sha256`.
2. YAML inválido por bloque `concurrency` duplicado: tumbó tres workflows; corregido.
3. `habitat.detectar()` invocado por CI sin existir: implementado.
4. Duplicado de `Recurso` en CHRONOS: retirado; lock entre procesos sigue pendiente.
5. Resultado de "azar" mal calculado en la primera versión del experimento de cooperación: corregido.

## 6. Intenciones (sujetas a auditoría)

1. **Momentum de precio**: convertirlo en experimento pre-registrado con entrenamiento/validación/reservado y costes; si no sobrevive, se rechaza.
2. **Segunda fuente de información real** para cacao/cobre: noticias (GDELT) o datos locales (ANECACAO, Cochilco); repetir la compuesta solo si el error es independiente.
3. **CHRONOS**: lock entre procesos con prueba de carrera.
4. **Estrés ecosistémico A/B/C/D** solo cuando exista una cooperación que mejore.
5. **Publicar** cada resultado en `estado`, incluidos los negativos.

## 7. Preguntas para el auditor

1. ¿Los artefactos de `estado` corresponden a los commits que dicen?
2. ¿Las pruebas demuestran lo que afirman o solo que el código corre?
3. ¿Hay fuga de información en los experimentos de mercado (walk-forward, reservado)?
4. ¿El registro de capacidades mide capacidades o solo actividad?
5. ¿El sandbox aísla de verdad (red, subproceso, escritura)?
6. ¿La publicación es recuperable e íntegra ante interrupción?
7. ¿Alguna afirmación del proyecto carece de artefacto?

## 8. Reproducción sin claves

```bash
python -m unittest tests.test_chronos_resiliencia tests.test_habitat -v
python -m micelio.organismo.sintetico
python -m micelio.organismo.macro
python -m micelio.habitat.acumulacion --salida .runs/registro.json
```

Datos: FRED (cacao/cobre/macro) y Dukascopy (ticks), ambos públicos y sin clave.

## 9. Límites declarados

- Una sola máquina; sandbox Windows bloquea pipes de Git y named pipes de MT5.
- Sin usuarios reales ni ingresos.
- Bancos de herramientas y familias de prueba diseñados por el autor; no son evidencia de capacidad general.
- n pequeño en varios experimentos; IC y p-valores sin corrección múltiple.
- El momentum es una hipótesis, no una capacidad registrada.

## 10. Afirmaciones que NO se hacen

- Que MICELIO sea autónomo de forma verificada más allá de las corridas programadas.
- Que gane dinero o tenga ventaja en trading.
- Que coopere mejor que una colonia sola (falló en real; solo funciona en sintético).
- Que herede capacidades de forma general más allá de los casos demostrados.
