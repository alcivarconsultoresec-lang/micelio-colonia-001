"""Pruebas del registro de linajes y de la herencia de capacidades."""
import os
import tempfile
import unittest

try:
    from .helpers import fresh_dir
except ImportError:  # discover -s tests
    from helpers import fresh_dir

from micelio.lineage import Lineage


def spore(sid, parent=None, generation=1, capabilities=None, score=0.5):
    return {
        "spore_id": sid,
        "parent_id": parent,
        "generation": generation,
        "genome_hash": "hash-" + sid,
        "genome": {
            "id": sid,
            "generacion": generation,
            "capacidades": list(capabilities or []),
        },
        "selection_score": score,
        "status": "latente",
    }


class TestLineage(unittest.TestCase):
    def setUp(self):
        self.root = fresh_dir("lineage-")
        self.path = os.path.join(self.root, "lineage.json")
        self.lineage = Lineage(self.path)

    def test_registro_basico_y_persistencia(self):
        self.lineage.register(spore("g1", capabilities=["a"]), cycle=1)
        self.lineage.register(spore("g2", parent="g1", generation=2, capabilities=["b"]), cycle=2)
        self.assertIn("g1", self.lineage.data["nodes"])
        self.assertIn("g2", self.lineage.data["nodes"])
        self.assertEqual(self.lineage.ancestors("g2"), ["g1"])
        self.assertEqual(self.lineage.lineage_depth("g2"), 1)
        reloaded = Lineage(self.path)
        self.assertEqual(reloaded.node("g2")["parent_id"], "g1")
        self.assertEqual(reloaded.stats()["nodes"], 2)

    def test_herencia_de_capacidades(self):
        self.lineage.register(spore("raiz", capabilities=["a"]), cycle=1)
        self.lineage.register(spore("hija", parent="raiz", generation=2), cycle=2)
        self.lineage.register(spore("nieta", parent="hija", generation=3, capabilities=["b"]), cycle=3)
        self.assertEqual(self.lineage.capabilities_of("hija"), ["a"])
        self.assertEqual(self.lineage.capabilities_of("nieta"), ["a", "b"])
        self.assertEqual(self.lineage.inherited_capabilities("nieta"), ["a"])

    def test_padre_desconocido_crea_placeholder(self):
        self.lineage.register(spore("hija", parent="padre_externo", generation=2), cycle=2)
        self.assertTrue(self.lineage.data["nodes"]["padre_externo"]["placeholder"])
        stats = self.lineage.stats()
        self.assertEqual(stats["placeholders"], 1)
        self.assertEqual(stats["edges"], 1)

    def test_stats_y_arbol(self):
        self.lineage.register(spore("raiz", capabilities=["a", "b"]), cycle=1)
        self.lineage.register(spore("h1", parent="raiz", generation=2), cycle=2)
        self.lineage.register(spore("h2", parent="raiz", generation=2), cycle=2)
        self.lineage.register(spore("n1", parent="h1", generation=3, capabilities=["c"]), cycle=3)
        stats = self.lineage.stats()
        self.assertEqual(stats["nodes"], 4)
        self.assertEqual(stats["max_generation"], 3)
        self.assertGreaterEqual(stats["max_depth"], 2)
        self.assertEqual(stats["branching"]["max_children"], 2)
        self.assertEqual(stats["capability_frequency"]["a"], 1)
        tree = self.lineage.public_tree()
        self.assertEqual(len(tree), 4)
        self.assertIn("capabilities", tree[0])

    def test_sin_padre_no_crea_arista(self):
        self.lineage.register(spore("solo"), cycle=1)
        self.assertEqual(self.lineage.data["edges"], [])
        self.assertEqual(self.lineage.ancestors("solo"), [])


if __name__ == "__main__":
    unittest.main()

