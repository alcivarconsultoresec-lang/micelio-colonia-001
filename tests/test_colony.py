"""Pruebas de integración del motor de colonia MICELIO v3."""
import json
import os
import unittest

from micelio.colony import ColonyEngine
from micelio.evolution_engine import SAFE_LIMITS
from tests.helpers import fresh_repo


class TestColonia(unittest.TestCase):
    def test_ciclo_evolutivo_completo(self):
        repo = fresh_repo("colonia-ciclo-")
        engine = ColonyEngine(repo)
        history = [engine.run_generation() for _ in range(6)]
        self.assertEqual([item["cycle"] for item in history], list(range(1, 7)))
        self.assertGreater(history[-1]["best_evaluation"], history[0]["best_evaluation"],
                           "la selección debe mejorar el mejor puntaje evaluado")

        state = engine.load_state()
        self.assertIn("virtual_spores", state)
        self.assertLessEqual(len(state["virtual_spores"]), SAFE_LIMITS["max_survivors"])
        self.assertEqual(state["safety_limits"]["replication_mode"], "virtual_only")
        self.assertGreaterEqual(state["generation"], 2)
        self.assertGreaterEqual(state["cycles"], 6)

        stats = engine.lineage.stats()
        self.assertGreaterEqual(stats["nodes"], len(state["virtual_spores"]))
        self.assertGreaterEqual(stats["max_depth"], 2)
        self.assertGreaterEqual(stats["capabilities_distinct"], 1)

        economy = engine.ledger.summary()["total"]
        self.assertGreater(economy["records"], 0)
        self.assertGreater(economy["cost_cents"], 0)
        self.assertGreater(economy["tokens_in"] + economy["tokens_out"], 0)
        self.assertGreaterEqual(economy["capability_value_usd"], 0)

        # Recursos y comunicación entre unidades.
        self.assertIn("resources", state)
        self.assertIn("communication", state)
        self.assertGreater(state["resources"]["allocated"], 0)
        self.assertGreater(state["communication"]["totals"]["messages"], 0)
        self.assertGreaterEqual(state["communication"]["totals"]["capabilities_transferred"], 1)
        kinds = {record["kind"] for record in engine.ledger.records}
        self.assertIn("recurso", kinds)
        for path in ("memory/resources.json", "memory/communication.jsonl",
                     "memory/pheromones.json"):
            self.assertTrue(os.path.exists(os.path.join(repo, path)), path)

        # El ciclo reutiliza roles y tejidos recuperados.
        self.assertGreaterEqual(len(state.get("roles_summary", {})), 2)
        self.assertIn("tissues", state)
        self.assertIn("organs", state)

        # Informes compatibles con el dashboard original.
        for path in ("output/autoconciencia.json", "output/selection_report.json",
                     "output/colony_metrics.json", "output/lineage.json",
                     "output/economy.json", "docs/data/metrics.json",
                     "docs/data/economy.json", "memory/episodes.jsonl"):
            self.assertTrue(os.path.exists(os.path.join(repo, path)), path)

        with open(os.path.join(repo, "output", "colony_metrics.json"),
                  "r", encoding="utf-8") as fh:
            metrics = json.load(fh)
        self.assertEqual(metrics["engine_version"], "3.0")
        self.assertIn("lineage", metrics)
        self.assertIn("economy", metrics)

    def test_limites_de_seguridad_y_cotas(self):
        repo = fresh_repo("colonia-limites-")
        engine = ColonyEngine(repo)
        for _ in range(4):
            engine.run_generation()
        state = engine.load_state()
        for spore in state["virtual_spores"]:
            strategy = spore["genome"]["estrategia"]
            self.assertGreaterEqual(strategy["temperatura"], SAFE_LIMITS["min_temperature"])
            self.assertLessEqual(strategy["temperatura"], SAFE_LIMITS["max_temperature"])
            self.assertGreaterEqual(strategy["exploracion"], SAFE_LIMITS["min_exploration"])
            self.assertLessEqual(strategy["exploracion"], SAFE_LIMITS["max_exploration"])
            self.assertGreaterEqual(strategy["tasa_mutacion"], 0.01)
            self.assertLessEqual(strategy["tasa_mutacion"], 0.5)
        self.assertLessEqual(len(state["virtual_spores"]), SAFE_LIMITS["max_survivors"])

    def test_diversidad_de_castas(self):
        repo = fresh_repo("colonia-diversidad-")
        engine = ColonyEngine(repo)
        for _ in range(6):
            engine.run_generation()
        state = engine.load_state()
        roles = engine._role_counts(state["virtual_spores"])
        self.assertGreaterEqual(len(roles), 2, f"castas observadas: {dict(roles)}")
        self.assertIsNotNone(state["selection"].get("research_slot"))

    def test_determinismo(self):
        sequences = []
        for index in range(2):
            repo = fresh_repo(f"colonia-det-{index}-")
            engine = ColonyEngine(repo)
            history = [engine.run_generation() for _ in range(3)]
            sequences.append([item["best_evaluation"] for item in history])
            sequences.append(sorted(spore["spore_id"] for spore in
                                    engine.load_state()["virtual_spores"]))
        self.assertEqual(sequences[0], sequences[2])
        self.assertEqual(sequences[1], sequences[3])

    def test_adopcion_de_estado_vivo(self):
        origen = fresh_repo("colonia-origen-")
        engine_a = ColonyEngine(origen)
        for _ in range(2):
            engine_a.run_generation()
        source = os.path.join(origen, "memory", "colony_state.json")
        previo = json.load(open(source, encoding="utf-8"))

        destino = fresh_repo("colonia-destino-")
        engine_b = ColonyEngine(destino)
        imported = engine_b.import_state(source)
        self.assertGreater(imported["spores"], 0)
        self.assertGreaterEqual(imported["registered_in_lineage"], 0)
        status = engine_b.status_summary()
        self.assertEqual(status["cycles"], previo["cycles"])
        engine_b.run_generation()
        after = engine_b.load_state()
        self.assertEqual(after["cycles"], previo["cycles"] + 1)
        self.assertGreaterEqual(engine_b.lineage.stats()["nodes"], len(after["virtual_spores"]))

    def test_paridad_de_formato_con_motor_original(self):
        repo = fresh_repo("colonia-paridad-")
        engine = ColonyEngine(repo)
        engine.run_generation()
        from micelio.evolution_engine import EvolutionEngine
        legacy = EvolutionEngine(repo)
        state = legacy.load_state()
        self.assertIn("virtual_spores", state)
        self.assertIn("selection", state)
        self.assertIn("last_decision", state)


    def test_evaluador_externo_modula_el_fitness(self):
        repo = fresh_repo("colonia-externa-")
        calls = []

        def external(spore):
            calls.append(spore["spore_id"])
            return {"score": 0.95, "task": "real"}

        engine = ColonyEngine(repo, external_evaluator=external)
        engine.run_generation()
        state = engine.load_state()
        self.assertTrue(calls)
        evaluated = [s for s in state["virtual_spores"] if s.get("evaluation", {}).get("external")]
        self.assertTrue(evaluated)
        evaluation = evaluated[0]["evaluation"]
        self.assertIn("external_weight", evaluation)
        self.assertAlmostEqual(evaluation["external"]["score"], 0.95)
        self.assertGreater(evaluation["score"], evaluation["synthetic_score"])


if __name__ == "__main__":
    unittest.main()
