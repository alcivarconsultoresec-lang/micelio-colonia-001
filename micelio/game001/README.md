# MICELIO GAME-001A.1

Primer hábitat jugable de MICELIO. Es un juego experimental de secuencias de barras y operaciones simuladas; no conecta con brokers ni utiliza dinero real.

## Ejecutar localmente

Desde la raíz del repositorio, con Python 3.10+:

~~~bash
python -m micelio.game001.play
~~~

Acciones:
- `w`: avanzar sin posición nueva
- `l`: abrir una posición larga
- `s`: abrir una posición corta
- `c`: cerrar la posición
- `q`: salir

## Pruebas

~~~bash
python -m unittest tests.test_game001 -v
~~~

## Estado

GAME-001A.1 ofrece un entorno determinista por semilla, una ventana de barras OHLCV, una posición a la vez, comisiones de entrada y salida, liquidación al final del episodio y registro de operaciones. Contrato A.1: la recompensa es exactamente el cambio de patrimonio (sin bono ni redondeo), la equidad abierta reserva la comisión de salida, las acciones legales dependen del estado y HOLD ya no existe (WAIT es contextual). Todavía no contiene un agente que aprenda; eso corresponde a GAME-001B.

La observación no incluye indicadores ni etiquetas estratégicas. El simulador conoce el estado estructurado para ejecutar las reglas y calcular resultados; el aprendiz recibe únicamente la observación declarada.


## Proveedores (commit 2)

El motor ya no conoce el origen de los datos. Recibe un proveedor:

- `BarProvider`: barras deterministas; la ejecución es el Open de la barra
  siguiente, con Bid == Ask (fixture simplificado, no una propiedad de mercado).
- `TickProvider`: ticks sintéticos con timestamp, Bid y Ask; la ejecución usa el
  primer tick estrictamente posterior al instante de decisión. Abrir largo y
  cerrar corto se pagan al Ask; abrir corto y cerrar largo, al Bid.

Los feeds de ticks se validan en el borde: timestamps estrictamente crecientes,
valores finitos y positivos, Bid <= Ask. No se ordenan ni se corrigen en
silencio. Todavía no hay proveedor histórico real: este commit solo demuestra
que el mismo motor funciona con dos fuentes distintas y sin mirar hacia delante.


## Presupuesto y continuidad

- `budget.py`: cortacircuitos para llamadas externas de pago. Si el saldo no está
  confirmado, opera en modo seguro y rechaza llamadas; protege una reserva y
  aplica límites por llamada y sesión. No lee ni guarda claves.
- `continuidad.py`: checkpoints locales de un episodio (config + estado) para
  reanudar sin repetir pasos, sin red y sin DeepSeek. Solo serializa episodios
  con proveedor de barras reconstruible por semilla.

Ninguno de los dos requiere conexión: el simulador sigue aprendiendo y
persistiendo aunque no exista saldo de un modelo externo.


## Aprendiz local (GAME-001B)

- `features.py`: vector causal (retornos, rangos, lado, restante) y estado
  discretizado; no usa estado privado ni barras futuras.
- `qlearning.py`: Q-learning tabular con máscara de acciones legales; guarda y
  recupera el modelo en JSON.
- `train.py`: entrenamiento/evaluación por CLI sin red y sin clave:
  `python -m micelio.game001.train --episodios 200 --eval-semillas 30`.
- `evaluate.py`: evaluación pareada contra baseline aleatorio con bootstrap.


## Robustez

`python -m micelio.game001.robustez --entrenamientos 5 --episodios 200` entrena
varias semillas y evalúa cada modelo contra el mismo baseline en semillas no
usadas al entrenar. Resultado local (5/5 positivos): media +3.64 de equidad,
IC95 entre modelos [3.54, 3.71]. Es un mundo sintético: señal consistente, no
competencia en mercado real.


## Matriz experimental (GAME-001C)

- `escenarios.py`: diez familias deterministas (tendencias, lateral, volatilidad
  alta/baja, cambio de régimen, falsas rupturas, ruido, huecos, costes distintos,
  combinado), cada una con sus barras y comisión.
- `matriz.py`: perfiles `smoke`, `standard` y `full`; entrena modelos con semillas
  independientes y evalúa contra tres baselines congelados (WAIT, aleatorio,
  impulso) en semillas disjuntas. Métricas por familia, no solo equidad final.

El perfil `full` (2.000 episodios × 10 entrenamientos, 300 semillas) es viable
pero costoso; se ejecuta bajo demanda y los resultados se guardan en `.runs/`.
