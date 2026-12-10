# MICELIO GAME-001A

Primer hábitat jugable de MICELIO. Es un juego experimental de secuencias de barras y operaciones simuladas; no conecta con brokers ni utiliza dinero real.

## Ejecutar localmente

Desde la raíz del repositorio, con Python 3.10+:

~~~bash
python -m micelio.game001.play
~~~

Acciones:
- `w`: avanzar sin posición nueva
- `h`: mantener la posición abierta y avanzar
- `l`: abrir una posición larga
- `s`: abrir una posición corta
- `c`: cerrar la posición
- `q`: salir

## Pruebas

~~~bash
python -m unittest tests.test_game001 -v
~~~

## Estado

GAME-001A ofrece un entorno determinista por semilla, una ventana de barras OHLCV, una posición a la vez, comisiones de entrada y salida, liquidación al final del episodio y registro de operaciones. Todavía no contiene un agente que aprenda; eso corresponde a GAME-001B.

La observación no incluye indicadores ni etiquetas estratégicas. El simulador conoce el estado estructurado para ejecutar las reglas y calcular resultados; el aprendiz recibe únicamente la observación declarada.
