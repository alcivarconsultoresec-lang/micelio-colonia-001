# Demostración de MICELIO en un hábitat vivo

Esta entrega ejecuta una espora persistente en CartPole mediante Gymnasium. La espora percibe el vector de estado, elige una acción, recibe la consecuencia y actualiza su tabla Q y su mapa del hábitat. El proceso conserva identidad y memoria, sirve una dashboard HTTP local y vuelve a evaluar la política cada 5.000 pasos de aprendizaje frente a una acción aleatoria en 20 semillas reservadas.

## Iniciar y detener

En Windows, ejecuta EJECUTAR_DEMOSTRACION_MICELIO.bat. La dashboard abre en http://127.0.0.1:8890 y se actualiza cada tres segundos. DETENER_DEMOSTRACION_MICELIO.bat detiene solo el contenedor del hábitat.

La demostración tiene un Dockerfile y un archivo Compose independientes. No arranca Freqtrade ni modifica el servicio de trading.

## Evidencia y límites

Cada ronda evaluada se agrega a .runs/ejecucion-viva-*/evaluaciones.jsonl. El estado, la tabla Q y el mapa quedan en la misma carpeta para reanudar el aprendizaje. /health informa fase, identidad, hábitat, episodios, pasos y errores.

Este experimento puede mostrar adaptación en CartPole; por sí solo no demuestra inteligencia general ni rentabilidad. La reproducción, selección poblacional y transferencia de capacidades no forman parte de esta entrega. Primero debe quedar demostrada una espora que opera, guarda experiencia y cambia su conducta en un hábitat observable.
