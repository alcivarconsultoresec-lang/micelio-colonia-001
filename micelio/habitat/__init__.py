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
from .freqtrade import HabitatFreqtrade

__all__ = ["Habitat", "Herramienta", "Planificador", "HabitatFreqtrade", "detectar"]


def detectar():
    """Descubrimiento real del habitat: modulos, familias y registro accesible.

    No inventa: comprueba importabilidad y existencia de archivos.
    """
    import importlib.util
    import os
    modulos = {}
    for nombre in ("nucleo", "sandbox", "manifiesto", "programador", "comunicacion",
                   "misiones", "observatorio", "experimento", "cooperacion", "experimento_cooperacion", "evolucion_familias",
                   "mutacion", "adaptacion", "adquisicion", "chronos", "acumulacion"):
        modulos[nombre] = importlib.util.find_spec("micelio.habitat." + nombre) is not None
    familias = []
    try:
        from . import evolucion_familias as ef
        familias = sorted(ef.FAMILIAS)
    except Exception:
        pass
    registro = os.path.join("estado", "capacidades", "registro.json")
    return {
        "arquitectura": "C (ecosistema de colonias)",
        "modulos": modulos,
        "familias_de_capacidades": familias,
        "registro_local": os.path.exists(registro),
        "registro_remoto": "rama estado: capacidades/registro.json",
    }
