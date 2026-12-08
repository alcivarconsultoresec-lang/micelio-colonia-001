"""Pruebas del bus de comunicaciÃ³n y de la herencia horizontal."""
import json
import os
import tempfile
import unittest

try:
    from .helpers import fresh_dir
except ImportError:  # discover -s tests
    from helpers import fresh_dir

from micelio.communication import MessageBus, broadcast_capabilities


def spore(sid, exploration=0.9, role="analista", capabilities=None):
    return {
        "spore_id": sid,
        "role": role,
        "genome": {
            "id": sid,
            "capacidades": list(capabilities or ["generar_respuesta"]),
            "estrategia": {"temperatura": 0.6, "exploracion": exploration,
                           "tasa_mutacion": 0.1},
        },
    }


class TestCommunication(unittest.TestCase):
    def setUp(self):
        self.root = fresh_dir("comm-")
        self.bus = MessageBus(self.root)

    def test_envio_y_buzon_con_ttl(self):
        self.bus.send("a", "b", "nota", {"texto": "hola"}, cycle=1, ttl=2)
        self.assertEqual(len(self.bus.inbox("b", 2)), 1)
        self.assertEqual(len(self.bus.inbox("b", 4)), 0)
        self.assertEqual(len(self.bus.inbox("c", 2)), 0)

    def test_broadcast_llega_a_todos(self):
        self.bus.broadcast("a", "alerta", {"kind": "energia_baja"}, cycle=1)
        self.assertEqual(len(self.bus.inbox("z", 1)), 1)
        self.assertEqual(self.bus.state["totals"]["broadcasts"], 1)

    def test_feromonas_deposito_lectura_y_decaimiento(self):
        self.bus.deposit("exploracion", 10.0, cycle=1)
        self.assertAlmostEqual(self.bus.read_channel("exploracion"), 10.0)
        self.bus.decay(0.5)
        self.assertAlmostEqual(self.bus.read_channel("exploracion"), 5.0)
        reloaded = MessageBus(self.root)
        self.assertAlmostEqual(reloaded.read_channel("exploracion"), 5.0)

    def test_herencia_horizontal_de_capacidad(self):
        spores = [spore(f"g{i}", exploration=0.95) for i in range(20)]
        self.bus.send("elite", "*", "capacidad", {"capability": "planificacion"},
                      cycle=1, ttl=2)
        summary = self.bus.deliver(spores, 1)
        self.assertGreaterEqual(len(summary["transferred"]), 1)
        learned = [item for item in summary["transferred"]
                   if item["capability"] == "planificacion"]
        self.assertTrue(learned)
        self.assertGreaterEqual(self.bus.state["totals"]["capabilities_transferred"], 1)
        receptor = next(s for s in spores if s["spore_id"] == learned[0]["unit"])
        self.assertIn("planificacion", receptor["genome"]["capacidades"])

    def test_no_duplica_capacidad_existente(self):
        spores = [spore("g0", exploration=0.95, capabilities=["planificacion"])]
        self.bus.send("elite", "*", "capacidad", {"capability": "planificacion"},
                      cycle=1, ttl=2)
        summary = self.bus.deliver(spores, 1)
        self.assertEqual(summary["transferred"], [])

    def test_broadcast_de_capacidades_de_elites(self):
        spores = [spore("a", capabilities=["estabilidad"]),
                  spore("b", capabilities=["cooperacion"])]
        shared = broadcast_capabilities(self.bus, spores, cycle=1)
        self.assertEqual(shared, 2)
        self.assertEqual(self.bus.state["totals"]["messages"], 2)

    def test_historial_persistente(self):
        self.bus.send("a", "b", "nota", {}, cycle=1)
        self.bus.send("b", "a", "nota", {}, cycle=2)
        self.assertEqual(len(self.bus.history()), 2)
        with open(os.path.join(self.root, "communication.jsonl"), encoding="utf-8") as fh:
            lines = [json.loads(line) for line in fh if line.strip()]
        self.assertEqual(len(lines), 2)


if __name__ == "__main__":
    unittest.main()

