"""API unificada de capacidades MICELIO.

Expone el sistema versionado v5 y conserva el subsistema de capacidades
experimentales del paquete bajo ``sistema``.
"""
from ..capacidades_v5 import *  # noqa: F401,F403
from . import sistema
