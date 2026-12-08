"""MICELIO v3 — runtime de colonia evolutiva recuperado y operativo."""

from .brain import HybridBrain, OfflineBrain
from .colony import ColonyEngine
from .economy import Ledger
from .evaluator import SporeEvaluator
from .lineage import Lineage

__version__ = "3.0.0"

__all__ = [
    "ColonyEngine",
    "Ledger",
    "Lineage",
    "OfflineBrain",
    "HybridBrain",
    "SporeEvaluator",
]
