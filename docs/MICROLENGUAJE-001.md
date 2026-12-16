# MICROLENGUAJE-001 — transferencia determinista entre colonias

## Objetivo del primer incremento

Demostrar una transferencia técnica acotada: una colonia emisora define un
microlenguaje mediante reglas declarativas; una colonia receptora, sin conocer
previamente sus alias, importa el paquete, valida su gramática y ejecuta el
programa sobre un caso nuevo.

## Implementación

- Runtime: `micelio/habitat/microlenguaje.py`.
- Pruebas: `tests/test_microlenguaje.py`.
- El paquete incluye versión de esquema, identidad/versionado del lenguaje,
  reglas alias -> operador y una secuencia de aplicación de reglas.
- El receptor valida y ejecuta con un conjunto cerrado de operadores:
  `get`, `number`, `multiply`, `add`, `round`.
- La huella SHA-256 identifica el contenido exacto del paquete.
- No se ejecuta código recibido: no hay `eval`, `exec`, imports dinámicos,
  acceso a red ni llamadas arbitrarias.

## Prueba reproducible

Colonia A define las reglas simbólicas `⟐`, `∿`, `✣`, `⊕`.
El programa extrae `pedido.unidades`, convierte a número, multiplica por 2
y suma 1. Colonia B importa el paquete sin preconfigurar esos alias y resuelve
un pedido nuevo con 7 unidades: resultado esperado 15. También se verifica
persistencia mediante exportación/importación, huella estable y rechazo de
operadores y argumentos no permitidos.

Ejecutar:

```bash
python -m unittest tests.test_microlenguaje -v
```

## Qué demuestra y qué no

**Demuestra si pasan las pruebas:** portabilidad de una gramática declarativa,
interpretación determinista de alias desconocidos, ejecución de un programa
recibido en datos nuevos, integridad por huella y rechazo de operadores no
permitidos.

**Todavía no demuestra:** invención autónoma de símbolos, aprendizaje semántico
desde ejemplos, negociación entre colonias, composición espontánea de reglas,
mejora de la comunicación ni transferencia de una capacidad general. El
receptor conoce el conjunto base de operadores; aprende el mapeo y la secuencia
del lenguaje recibido, no crea por sí mismo nuevos operadores.

## Siguiente incremento condicionado a evidencia

Solo después de ejecutar estas pruebas en CI: añadir una colonia que proponga
una regla compuesta nueva a partir de operadores existentes; medirla contra
una línea base sin microlenguaje y comprobar compatibilidad/versionado. La
evolución de operadores nuevos queda fuera de este primer paso.
