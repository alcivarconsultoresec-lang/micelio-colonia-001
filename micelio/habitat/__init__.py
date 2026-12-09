"""MICELIO · primer hábitat de un ecosistema digital expansivo (arquitectura C).

Capas:
- ``nucleo``: identidad, colonias, recursos, memoria, eventos, ciclos, checkpoints.
- ``sandbox``: ejecución aislada de artefactos en procesos separados.
- ``manifiesto``: capacidades heredables con contrato, hash, pruebas y procedencia.
- ``programador``: programación determinista de herramientas y composición.
- ``comunicacion``: tablero compartido (estigmergia) y buzones directos.
- ``misiones``: planificador persistente y reanudable.
- ``observatorio``: HTML generado desde el estado real.
- ``experimento``: prueba de fuego de cooperación y composición.
"""

from .manifiesto import Herramienta
from .misiones import Planificador
from .nucleo import Habitat

__all__ = ["Habitat", "Herramienta", "Planificador"]
