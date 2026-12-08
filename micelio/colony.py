"""Colonia MICELIO v3: evoluciÃ³n con linajes, evaluaciÃ³n objetiva y economÃ­a.

Se apoya en el motor recuperado (``EvolutionEngine``) y en los mÃ³dulos originales
de roles y tejidos; aÃ±ade las capas que la colonia 001 no tenÃ­a:

- **linajes** persistentes con herencia de capacidades y profundidad verificable,
- **evaluaciÃ³n por desempeÃ±o** (no por proveedor de IA),
- **selecciÃ³n multicriterio** con cuota de diversidad de castas y plaza de
  investigaciÃ³n (no se elimina una espora sÃ³lo por no producir ingresos),
- **contabilidad econÃ³mica** por unidad y generaciÃ³n,
- **determinismo** (ids y mutaciones derivados de semilla, no del reloj).
"""

import copy
import hashlib
import json
import os
import random
import statistics
import time
from collections import Counter
from datetime import datetime, timezone

from .brain import HybridBrain
from .communication import ROLE_CHANNELS, MessageBus, broadcast_capabilities
from .economy import Ledger
from .evaluator import SporeEvaluator
from .evolution_engine import SAFE_LIMITS, EvolutionEngine
from .lineage import Lineage, _hash_genome
from .resources import ResourcePool
from .role_specializer import ROLE_RULES, RoleSpecializer
from .tissue_builder import TissueBuilder


# Perfiles objetivo por casta (para mutaciÃ³n dirigida por diversidad).
ROLE_TARGETS = {
    "exploradora": {"temperatura": 0.70, "exploracion": 0.85, "tasa_mutacion": 0.30},
    "estabilizadora": {"temperatura": 0.65, "exploracion": 0.25, "tasa_mutacion": 0.05},
    "analista": {"temperatura": 0.60, "exploracion": 0.35, "tasa_mutacion": 0.12},
    "arquitecta": {"temperatura": 1.00, "exploracion": 0.50, "tasa_mutacion": 0.18},
    "colonizadora": {"temperatura": 0.70, "exploracion": 0.75, "tasa_mutacion": 0.14},
}

EXISTENCE_CENTS = 0.5          # coste de existencia por espora/ciclo (estimado)
CAPABILITY_VALUE_USD = 0.25    # valor nominal de investigaciÃ³n por capacidad
DIVERSITY_MUTATION_RATE = 0.35 # probabilidad de mutaciÃ³n dirigida a una casta ausente
MAX_HISTORY = 200


def _now():
    return datetime.now(timezone.utc).isoformat()


class ColonyEngine(EvolutionEngine):
    """Motor de colonia con herencia, evaluaciÃ³n y contabilidad."""

    VERSION = "3.0"

    def __init__(self, repo_dir, *, price_table=None, prefer_local_ai=False,
                 external_evaluator=None):
        super().__init__(repo_dir)
        self.external_evaluator = external_evaluator
        self.lineage = Lineage(os.path.join(self.memory_dir, "lineage.json"))
        self.ledger = Ledger(os.path.join(self.memory_dir, "economics.jsonl"), price_table)
        self.evaluator = SporeEvaluator()
        self.roles = RoleSpecializer(repo_dir)
        self.tissues = TissueBuilder(repo_dir)
        self.brain = HybridBrain(repo_dir, prefer_local_ai=prefer_local_ai)
        self.bus = MessageBus(self.memory_dir)
        self.resources = ResourcePool(self.memory_dir)
        self._population_hint = []
        self._directed_role = "analista"

    # ------------------------------------------------------------ utilidades
    def _sync_lineage(self, state):
        registered = 0
        for spore in state.get("virtual_spores", []):
            sid = spore.get("spore_id")
            node = self.lineage.data["nodes"].get(sid) if sid else None
            if sid and (node is None or node.get("placeholder")):
                self.lineage.register(
                    spore, cycle=state.get("cycles"),
                    role=spore.get("role"), evaluation=spore.get("evaluation"))
                registered += 1
        return registered

    def _role_counts(self, spores):
        counts = Counter()
        for spore in spores:
            role = spore.get("role") or self.roles.classify_role(spore)
            counts[role] += 1
        return counts

    def _underrepresented_role(self, spores):
        counts = self._role_counts(spores)
        for role in ROLE_TARGETS:
            counts.setdefault(role, 0)
        # orden determinista: menor frecuencia y luego nombre
        return sorted(counts.items(), key=lambda item: (item[1], item[0]))[0][0]

    @staticmethod
    def _child_id(parent_id, cycle, index):
        digest = hashlib.sha1(f"{parent_id}|{cycle}|{index}".encode("utf-8")).hexdigest()
        return f"g_{digest[:8]}"

    def _spore_map(self, state):
        return {spore.get("spore_id"): spore for spore in state.get("virtual_spores", [])}

    # ------------------------------------------------------------ mutaciÃ³n
    def mutate_genome(self, parent_genoma, cycle_index, parent_source="root_genoma", index=0):
        """MutaciÃ³n determinista con herencia de capacidades y memoria.

        Conserva las cotas de ``SAFE_LIMITS`` del motor original y aÃ±ade IDs
        reproducibles, capacidades heredadas del linaje y mutaciÃ³n dirigida por
        diversidad de castas.
        """
        parent_id = parent_genoma.get("id", parent_source or "unknown")
        child_id = self._child_id(parent_id, cycle_index, index)
        rng = random.Random(f"{parent_id}|{cycle_index}|{index}|{child_id}")

        child = copy.deepcopy(parent_genoma)
        strategy = child.setdefault("estrategia", {})
        temperature = float(strategy.get("temperatura", 0.7) or 0.7)
        exploration = float(strategy.get("exploracion", 0.3) or 0.3)
        mutation_rate = float(strategy.get("tasa_mutacion", 0.1) or 0.1)

        directed_role = None
        if cycle_index > 2 and rng.random() < DIVERSITY_MUTATION_RATE:
            directed_role = getattr(self, "_directed_role", None) or self._underrepresented_role([])
            target = ROLE_TARGETS.get(directed_role, {})
            temperature = target.get("temperatura", temperature) + rng.uniform(-0.03, 0.03)
            exploration = target.get("exploracion", exploration) + rng.uniform(-0.03, 0.03)
            mutation_rate = target.get("tasa_mutacion", mutation_rate) + rng.uniform(-0.01, 0.01)

        strategy["temperatura"] = round(min(SAFE_LIMITS["max_temperature"],
                                           max(SAFE_LIMITS["min_temperature"],
                                               temperature + (0 if directed_role else rng.uniform(-0.10, 0.10)))), 3)
        strategy["exploracion"] = round(min(SAFE_LIMITS["max_exploration"],
                                            max(SAFE_LIMITS["min_exploration"],
                                                exploration + (0 if directed_role else rng.uniform(-0.08, 0.10)))), 3)
        strategy["tasa_mutacion"] = round(min(0.5, max(0.01,
                                                      mutation_rate + (0 if directed_role else rng.uniform(-0.025, 0.035)))), 3)

        inherited = self.lineage.capabilities_of(parent_id)
        capabilities = list(child.get("capacidades", []) or [])
        for capability in inherited:
            if capability not in capabilities:
                capabilities.append(capability)
        child["capacidades"] = capabilities

        memory = child.setdefault("memoria", {})
        memory["mejor_fitness"] = max(float(memory.get("mejor_fitness", 0.0) or 0.0),
                                      float(child.get("fitness", 0.0) or 0.0))
        actions = list(memory.get("ultimas_acciones", []) or [])[-5:]
        actions.append(f"nace en ciclo {cycle_index}")
        memory["ultimas_acciones"] = actions
        acquired = list(memory.get("capacidades_adquiridas", []) or [])
        for capability in inherited:
            if capability not in acquired:
                acquired.append(capability)
        memory["capacidades_adquiridas"] = acquired

        child["id"] = child_id
        child["linaje"] = parent_id
        child["generacion"] = int(child.get("generacion", 1)) + 1
        child["fitness"] = round(max(0.05, min(0.99, float(child.get("fitness", 0.5)) * rng.uniform(0.95, 1.05))), 4)
        child["estado"] = "latente"
        child.setdefault("metadatos", {})["ultima_actualizacion"] = _now()

        spore = {
            "spore_id": child_id,
            "parent_id": parent_id,
            "parent_source": parent_source,
            "generation": child["generacion"],
            "role": self.roles.classify_role({"genome": child}),
            "status": "latente",
            "created_at": _now(),
            "last_seen_at": _now(),
            "genome_hash": _hash_genome(child),
            "genome": child,
            "deployment": "not_deployed_virtual_only",
            "selection_score": 0,
            "selection_reason": "new_child_pending_selection",
            "born_cycle": cycle_index,
            "mutation": {
                "directed_role": directed_role,
                "temperature": strategy["temperatura"],
                "exploration": strategy["exploracion"],
                "mutation_rate": strategy["tasa_mutacion"],
            },
        }
        self.lineage.register(spore, cycle=cycle_index, role=spore["role"],
                              mutation=spore["mutation"])
        self.ledger.existence(child_id, child["generacion"], cents=EXISTENCE_CENTS)
        return spore

    # ---------------------------------------------------------- selecciÃ³n de padres
    def choose_parent_genome(self, state, base_genoma, cycle_index, index=0):
        """Elige padre priorizando candidatos Ã©lite y castas subrepresentadas."""
        candidates = state.get("selection", {}).get("active_candidates") or []
        survivors = state.get("selection", {}).get("survivors") or []
        pool_ids = [item.get("spore_id") for item in (candidates or survivors) if item.get("spore_id")]
        spore_map = self._spore_map(state)
        pool = [spore_map[sid] for sid in pool_ids if sid in spore_map]
        if not pool:
            return base_genoma, "root_genoma"

        rng = random.Random(f"parent|{cycle_index}|{index}|{len(pool)}")
        counts = self._role_counts(state.get("virtual_spores", []))
        top = pool[:min(5, len(pool))]
        under = sorted(counts.items(), key=lambda item: (item[1], item[0]))[0][0] if counts else None
        options = [spore for spore in top
                   if (spore.get("role") or self.roles.classify_role(spore)) == under]
        parent = (options[0] if options else rng.choice(top))
        return parent.get("genome", base_genoma), parent.get("spore_id", "elite_parent")

    # ------------------------------------------------------------- evaluaciÃ³n
    def evaluate_spore(self, spore, cycle_index):
        genome = spore.setdefault("genome", {})
        started = time.perf_counter()
        evaluation = self.evaluator.evaluate(genome)
        cpu_ms = (time.perf_counter() - started) * 1000.0
        # EvaluaciÃ³n externa opcional (p. ej. GRADER de tareas reales). El motor
        # sintÃ©tico sigue siendo el de regresiÃ³n; el externo modula el fitness
        # con un peso configurable para no depender de una sola seÃ±al.
        external = None
        if self.external_evaluator is not None:
            ext_started = time.perf_counter()
            try:
                external = self.external_evaluator(spore)
            except Exception as error:  # noqa: BLE001 - aislar fallo de evaluaciÃ³n
                external = {"score": None,
                            "error": f"{type(error).__name__}: {error}"}
            evaluation["external"] = external
            if isinstance(external, dict) and isinstance(external.get("score"), (int, float)):
                weight = float(os.getenv("MICELIO_EXTERNAL_WEIGHT", "0.5"))
                weight = max(0.0, min(1.0, weight))
                blended = ((1.0 - weight) * float(evaluation["score"])
                           + weight * float(external["score"]))
                evaluation["synthetic_score"] = evaluation["score"]
                evaluation["score"] = round(max(0.01, min(0.99, blended)), 6)
                evaluation["external_weight"] = weight
                evaluation["external_ms"] = round(
                    (time.perf_counter() - ext_started) * 1000.0, 3)
        genome["fitness"] = evaluation["score"]
        genome["estado"] = "evaluada"

        acquired = list(evaluation.get("acquired", []))
        capabilities = list(genome.get("capacidades", []) or [])
        for capability in acquired:
            if capability not in capabilities:
                capabilities.append(capability)
        genome["capacidades"] = capabilities
        memory = genome.setdefault("memoria", {})
        stored = list(memory.get("capacidades_adquiridas", []) or [])
        for capability in capabilities:
            if capability not in stored:
                stored.append(capability)
        memory["capacidades_adquiridas"] = stored
        memory["exitos"] = int(memory.get("exitos", 0) or 0) + 1
        memory["mejor_fitness"] = max(float(memory.get("mejor_fitness", 0.0) or 0.0), evaluation["score"])

        spore["evaluation"] = evaluation
        spore["selection_score"] = evaluation["score"]
        spore["role"] = self.roles.classify_role(spore)
        spore["role_description"] = ROLE_RULES[spore["role"]]
        spore["genome_hash"] = _hash_genome(genome)

        generation = int(spore.get("generation", genome.get("generacion", 1)) or 1)
        prompt = ("espora {sid} | objetivo {obj} | generacion {gen} | capacidades {caps}"
                  .format(sid=spore["spore_id"], obj=genome.get("objetivo", "general"),
                          gen=generation,
                          caps=",".join(genome.get("capacidades", []) or [])))
        brain_result = self.brain.generate(prompt, genome)
        usage = brain_result.get("usage", {}) or {}
        self.ledger.inference(
            spore["spore_id"], generation,
            provider=brain_result.get("provider", "offline"),
            model=brain_result.get("modelo", ""),
            tokens_in=int(usage.get("prompt_tokens", 0) or 0),
            tokens_out=int(usage.get("completion_tokens", 0) or 0),
            note="respuesta del ciclo (cerebro offline o proveedor local)")
        spore["brain"] = {
            "modo": brain_result.get("modo"),
            "modelo": brain_result.get("modelo"),
            "tokens": {"in": int(usage.get("prompt_tokens", 0) or 0),
                       "out": int(usage.get("completion_tokens", 0) or 0)},
        }
        self.ledger.evaluation(spore["spore_id"], generation,
                               score=evaluation["score"], cpu_ms=cpu_ms)
        self.ledger.capability_value(spore["spore_id"], generation,
                                     CAPABILITY_VALUE_USD * len(capabilities),
                                     note=f"{len(capabilities)} capacidades (valor de investigaciÃ³n)")
        self.lineage.update(spore["spore_id"], evaluation=evaluation,
                            role=spore["role"], capabilities=capabilities,
                            genome_hash=spore["genome_hash"])
        return evaluation

    # ------------------------------------------------------------- puntuaciÃ³n
    def score_spore(self, spore, cycle_index):
        evaluation = spore.get("evaluation") or {}
        base_fitness = float(evaluation.get("score") or spore.get("genome", {}).get("fitness", 0.5) or 0.5)
        genome = spore.get("genome", {})
        strategy = genome.get("estrategia", {})
        generation = int(spore.get("generation", genome.get("generacion", 1)) or 1)
        exploration = float(strategy.get("exploracion", 0.3) or 0.3)
        temperature = float(strategy.get("temperatura", 0.7) or 0.7)
        mutation_rate = float(strategy.get("tasa_mutacion", 0.1) or 0.1)

        balance = 0.0
        balance += max(0, 1 - abs(exploration - 0.55) / 0.55) * 0.072
        balance += max(0, 1 - abs(temperature - 0.72) / 0.72) * 0.060
        balance += max(0, 1 - abs(mutation_rate - 0.14) / 0.14) * 0.048

        novelty = min(0.06, generation * 0.007)
        stability = 0.04 if spore.get("status") in {"elite", "survivor", "latente"} else 0.0
        capabilities = genome.get("capacidades", []) or []
        economic = min(0.03, 0.01 * len(capabilities))
        role = spore.get("role") or self.roles.classify_role(spore)
        counts = self._role_counts(self._population_hint or [])
        median = statistics.median(list(counts.values())) if counts else 1
        diversity = 0.04 if counts.get(role, 0) <= median else 0.0
        age_penalty = min(0.10, max(0, cycle_index - generation) * 0.003)

        score = (base_fitness * 0.62) + balance + novelty + stability + economic + diversity - age_penalty
        return round(max(0.01, min(score, 0.97)), 4)

    # ----------------------------------------------------------- selecciÃ³n
    def select_population(self, state, cycle_index):
        self._population_hint = state.get("virtual_spores", [])
        population = list(state.get("virtual_spores", []))
        scored = []
        for spore in population:
            spore["selection_score"] = self.score_spore(spore, cycle_index)
            spore["last_seen_at"] = _now()
            scored.append(spore)
        scored.sort(key=lambda item: item.get("selection_score", 0), reverse=True)

        survivors_count = min(SAFE_LIMITS["max_survivors"], len(scored))
        active_count = min(SAFE_LIMITS["max_active_candidates"], len(scored))
        survivors = scored[:survivors_count]
        active = survivors[:active_count]

        # --- cuota de diversidad de castas: al menos una espora por casta disponible
        roles_present = {spore.get("role") for spore in survivors}
        for role in ROLE_TARGETS:
            if role in roles_present:
                continue
            candidate = next((spore for spore in scored[survivors_count:]
                              if spore.get("role") == role), None)
            if candidate is None:
                continue
            if len(survivors) < survivors_count:
                survivors.append(candidate)
            else:
                survivors[-1] = candidate
            roles_present.add(role)

        # --- plaza de investigaciÃ³n: una espora no Ã©lite se conserva por novedad,
        # aunque no produzca ingresos todavÃ­a (valor de investigaciÃ³n).
        active_ids = {spore["spore_id"] for spore in active}
        non_active = [spore for spore in survivors if spore["spore_id"] not in active_ids]
        research = None
        if non_active:
            research = max(non_active, key=lambda item: (
                len(item.get("genome", {}).get("capacidades", []) or []),
                int(item.get("generation", 0) or 0)))
            research["status"] = "research"
            research["selection_reason"] = "plaza_de_investigacion_por_novedad"

        # --- elitismo por evaluaciÃ³n: la mejor espora medida nunca se descarta
        survivor_ids = {spore["spore_id"] for spore in survivors}
        best_evaluated = max(
            scored, key=lambda item: float((item.get("evaluation") or {}).get("score") or 0))
        if best_evaluated["spore_id"] not in survivor_ids and survivors:
            survivors[-1] = best_evaluated
            best_evaluated["selection_reason"] = "elite_por_mejor_evaluacion"

        survivor_ids = {spore["spore_id"] for spore in survivors}
        extinct = [spore for spore in scored if spore["spore_id"] not in survivor_ids]
        active_ids = {spore["spore_id"] for spore in active}

        for spore in survivors:
            if spore["spore_id"] in active_ids:
                spore["status"] = "elite"
                spore["selection_reason"] = "top_fitness_candidate_for_activation"
            elif spore.get("status") != "research":
                spore["status"] = "survivor"
                spore["selection_reason"] = "kept_as_viable_latent_variant"

        extinct_summary = []
        for spore in extinct:
            spore["status"] = "extinct"
            extinct_summary.append({
                "spore_id": spore.get("spore_id"),
                "parent_id": spore.get("parent_id"),
                "selection_score": spore.get("selection_score"),
                "evaluation_score": (spore.get("evaluation") or {}).get("score"),
                "generation": spore.get("generation"),
                "role": spore.get("role"),
                "reason": "outcompeted_but_archive_kept",
            })

        # contribuciÃ³n de padres a sus hijas de este ciclo
        by_parent = {}
        for spore in scored:
            by_parent.setdefault(spore.get("parent_id"), []).append(spore)
        for parent_id, children in by_parent.items():
            if not parent_id or parent_id not in self.lineage.data["nodes"]:
                continue
            values = [(child.get("evaluation") or {}).get("score", 0.0) for child in children]
            if values:
                self.ledger.contribute(parent_id, cycle_index,
                                       round(sum(values) / len(values), 6),
                                       note=f"contribuciÃ³n media a {len(values)} descendientes")

        state["virtual_spores"] = survivors
        state["extinct_total"] = int(state.get("extinct_total", 0)) + len(extinct_summary)
        scores = [spore.get("selection_score", 0) for spore in survivors]
        selection = {
            "mode": "seleccion_multicriterio_v3",
            "active_candidates": self.public_spore_summary(active),
            "survivors": self.public_spore_summary(survivors),
            "extinct_last_cycle": extinct_summary[:25],
            "extinct_last_cycle_count": len(extinct_summary),
            "best_score": max(scores) if scores else 0,
            "average_score": round(statistics.mean(scores), 4) if scores else 0,
            "selection_pressure": round(len(extinct_summary) / max(1, len(scored)), 4),
            "roles": dict(self._role_counts(survivors)),
            "role_diversity": len(self._role_counts(survivors)),
            "research_slot": next((s["spore_id"] for s in survivors if s.get("status") == "research"), None),
        }
        state["selection"] = selection
        for spore in scored:
            self.lineage.update(spore["spore_id"], status=spore.get("status"),
                                selection_score=spore.get("selection_score"))
        return selection

    def public_spore_summary(self, spores):
        summary = []
        for spore in spores:
            genome = spore.get("genome", {})
            strategy = genome.get("estrategia", {})
            evaluation = spore.get("evaluation") or {}
            summary.append({
                "spore_id": spore.get("spore_id"),
                "parent_id": spore.get("parent_id"),
                "parent_source": spore.get("parent_source"),
                "generation": spore.get("generation"),
                "status": spore.get("status"),
                "role": spore.get("role"),
                "selection_score": spore.get("selection_score"),
                "evaluation_score": evaluation.get("score"),
                "fitness": genome.get("fitness"),
                "capabilities": list(genome.get("capacidades", []) or []),
                "temperature": strategy.get("temperatura"),
                "exploration": strategy.get("exploracion"),
                "mutation_rate": strategy.get("tasa_mutacion"),
                "deployment": spore.get("deployment"),
                "reason": spore.get("selection_reason"),
            })
        return summary

    # ---------------------------------------------------------------- ciclo
    def run_generation(self, base_genoma=None):
        state = self.load_state()
        self._sync_lineage(state)
        spores = state.get("virtual_spores", [])
        # Las esporas recuperadas de un estado antiguo se reevalÃºan con el criterio
        # actual para que la selecciÃ³n no compare escalas distintas.
        for spore in spores:
            if not spore.get("evaluation"):
                self.evaluate_spore(spore, int(state.get("cycles", 0)) + 1)
        if not spores:
            base = dict(base_genoma or {})
            base.setdefault("id", "g_3d16eb2f")
            base.setdefault("generacion", 1)
            base.setdefault("capacidades", ["generar_respuesta"])
            base.setdefault("estrategia", {"temperatura": 0.7, "exploracion": 0.3,
                                           "tasa_mutacion": 0.1})
            base.setdefault("energia", 100)
            base.setdefault("estado", "activo")
            base.setdefault("objetivo", "general")
            base.setdefault("especialidad", "analisis_texto")
            base.setdefault("memoria", {})
            base.setdefault("linaje", "root")
            base.setdefault("sentidos", ["lenguaje"])
            base.setdefault("metadatos", {"version_protocolo": "7.0"})
            base.setdefault("hash_integridad", _hash_genome(base))
        else:
            base = dict(spores[0].get("genome", {}))

        cycle_index = int(state.get("cycles", 0)) + 1
        # Recursos y comunicaciÃ³n: la generaciÃ³n ocurre dentro de un presupuesto
        # energÃ©tico y con seÃ±ales entre unidades (no es una poblaciÃ³n aislada).
        resource_summary = self.resources.distribute(spores, cycle_index)
        communication = self.bus.deliver(spores, cycle_index)
        active_ids = {item.get("spore_id") for item in
                      (state.get("selection", {}) or {}).get("active_candidates", [])}
        elite_spores = [spore for spore in spores if spore.get("spore_id") in active_ids]
        shared_capabilities = broadcast_capabilities(
            self.bus, elite_spores or spores, cycle_index, population=spores)

        current_count = len(spores)
        slots = max(0, SAFE_LIMITS["max_virtual_spores"] - current_count)
        affordable = self.resources.children_affordable(SAFE_LIMITS["max_children_per_cycle"])
        children_to_create = min(SAFE_LIMITS["max_children_per_cycle"], slots, affordable)
        self._directed_role = self._underrepresented_role(spores)

        children = []
        for index in range(children_to_create):
            parent_genome, parent_source = self.choose_parent_genome(
                state, base, cycle_index, index=index)
            spore = self.mutate_genome(parent_genome, cycle_index, parent_source, index=index)
            self.evaluate_spore(spore, cycle_index)
            children.append(spore)

        for child in children:
            self.resources.consume(self.resources.child_cost,
                                   note=f"reproducciÃ³n de {child['spore_id']}")
            self.ledger.resource(child["spore_id"], child.get("generation", 1),
                                 energy=self.resources.child_cost,
                                 note="coste energÃ©tico de reproducciÃ³n")
        for starved_id in (resource_summary.get("starved") or []):
            self.bus.send("colonia", starved_id, "alerta",
                          {"kind": "energia_baja",
                           "allocation": self.resources.allocation_for(starved_id)},
                          cycle=cycle_index, ttl=1)

        state.setdefault("virtual_spores", []).extend(children)
        selection = self.select_population(state, cycle_index)

        # Feromonas: la mejor evaluaciÃ³n de cada casta alimenta su canal y decae.
        role_scores = {}
        for spore in state.get("virtual_spores", []):
            role = spore.get("role") or "analista"
            score = float((spore.get("evaluation") or {}).get("score") or 0)
            role_scores[role] = max(role_scores.get(role, 0.0), score)
        for role, role_score in role_scores.items():
            self.bus.deposit(ROLE_CHANNELS.get(role, "memoria"),
                             round(role_score * 0.5, 4), cycle=cycle_index)
        self.bus.decay(0.85)

        current_best = max(
            [float((spore.get("evaluation") or {}).get("score") or 0)
             for spore in state.get("virtual_spores", [])], default=0.0)
        previous_best = float(state.get("last_best_evaluation") or 0.0)
        best_eval = max(previous_best, current_best)
        state["cycles"] = cycle_index
        state["generation"] = max(
            int(state.get("generation", 1) or 1),
            max([int(spore.get("generation", 1) or 1)
                 for spore in state.get("virtual_spores", [])], default=1))
        state["last_decision"] = "seleccion_multicriterio_v3"
        state["last_fitness"] = current_best
        state["last_best_evaluation"] = best_eval
        state["engine_version"] = self.VERSION
        state["safety_limits"] = SAFE_LIMITS
        state["lineage_stats"] = self.lineage.stats()
        state["economy"] = self.ledger.summary()["total"]
        state["resources"] = {
            **resource_summary,
            "available_after": round(self.resources.available(), 4),
            "consumed_children": round(self.resources.child_cost * len(children), 4),
            "totals": self.resources.summary()["totals"],
        }
        state["communication"] = {
            **communication,
            "shared_capabilities": shared_capabilities,
            "totals": dict(self.bus.state["totals"]),
            "channels": dict(self.bus.state["channels"]),
        }
        state["diversity"] = {
            "roles": dict(self._role_counts(state.get("virtual_spores", []))),
            "role_diversity": len(self._role_counts(state.get("virtual_spores", []))),
        }
        state["generation_metrics"] = self._generation_metrics(state, selection, cycle_index)
        history = list(state.get("history", []) or [])
        history.append({
            "cycle": cycle_index,
            "generation": state["generation"],
            "best_evaluation": best_eval,
            "best_current": current_best,
            "previous_best": previous_best,
            "delta": round(current_best - previous_best, 6),
            "average_selection": selection.get("average_score"),
            "children_created": len(children),
            "survivors": len(selection.get("survivors", [])),
            "extinct": selection.get("extinct_last_cycle_count", 0),
            "role_diversity": selection.get("role_diversity", 0),
            "spent_cents": self.ledger.summary()["total"]["cost_cents"],
            "resources_available": round(self.resources.available(), 4),
            "messages_delivered": communication.get("delivered", 0),
            "capabilities_transferred": len(communication.get("transferred", [])),
        })
        state["history"] = history[-MAX_HISTORY:]
        self.save_state(state)

        # Reutiliza los mÃ³dulos recuperados de roles/tejidos/Ã³rganos.
        self.roles.apply()
        self.tissues.build()
        state = self.load_state()

        episode = {
            "timestamp_utc": _now(),
            "cycle": cycle_index,
            "genoma_id": base.get("id"),
            "mode": "offline_heuristic",
            "fitness": best_eval,
            "children_created": len(children),
            "parent_sources": [spore.get("parent_id") for spore in children],
            "virtual_spores_total": len(state.get("virtual_spores", [])),
            "active_candidates": len(selection.get("active_candidates", [])),
            "survivors": len(selection.get("survivors", [])),
            "extinct_last_cycle_count": selection.get("extinct_last_cycle_count", 0),
            "best_score": selection.get("best_score", 0),
            "average_score": selection.get("average_score", 0),
            "selection_pressure": selection.get("selection_pressure", 0),
            "max_generation": state.get("generation"),
            "decision": state["last_decision"],
            "role_diversity": selection.get("role_diversity", 0),
            "capabilities_pool": sorted({cap for spore in state.get("virtual_spores", [])
                                         for cap in spore.get("genome", {}).get("capacidades", [])}),
            "lineage": self.lineage.stats(),
            "economy": self.ledger.summary()["total"],
            "resources": state.get("resources"),
            "communication": state.get("communication"),
        }
        self.append_episode(episode)
        episodes = self.read_recent_episodes(limit=50)

        self.save_state(state)  # conserva role_system/tissues/organs aÃ±adidos
        self._write_reports(state, selection, cycle_index, episodes, best_eval)
        return {
            "cycle": cycle_index,
            "generation": state.get("generation"),
            "children_created": len(children),
            "best_evaluation": best_eval,
            "best_current": current_best,
            "previous_best": previous_best,
            "delta": round(current_best - previous_best, 6),
            "survivors": len(selection.get("survivors", [])),
            "extinct": selection.get("extinct_last_cycle_count", 0),
            "role_diversity": selection.get("role_diversity", 0),
            "roles": selection.get("roles"),
            "capabilities_pool": episode["capabilities_pool"],
            "lineage": self.lineage.stats(),
            "economy": self.ledger.summary()["total"],
        }

    def _task_averages(self, state):
        tasks = {}
        evaluations = [(spore.get("evaluation") or {})
                       for spore in state.get("virtual_spores", [])]
        for name in ("bandido", "estabilidad", "planificacion", "cooperacion"):
            values = [e.get("tasks", {}).get(name, {}).get("score", 0)
                      for e in evaluations if e]
            tasks[name] = round(statistics.mean(values), 6) if values else 0
        return tasks

    def _generation_metrics(self, state, selection, cycle_index):
        spores = state.get("virtual_spores", [])
        evaluations = [(spore.get("evaluation") or {}) for spore in spores]
        tasks = {}
        for name in ("bandido", "estabilidad", "planificacion", "cooperacion"):
            values = [e.get("tasks", {}).get(name, {}).get("score", 0) for e in evaluations if e]
            tasks[name] = round(statistics.mean(values), 6) if values else 0
        return {
            "cycle": cycle_index,
            "evaluated": len([e for e in evaluations if e]),
            "best_evaluation": selection.get("survivors", [{}])[0].get("evaluation", {}).get("score"),
            "average_evaluation": round(statistics.mean(
                [e.get("score", 0) for e in evaluations if e]), 6) if any(evaluations) else 0,
            "tasks": tasks,
            "roles": selection.get("roles"),
        }

    def _write_reports(self, state, selection, cycle_index, episodes, best_eval):
        lineage_stats = self.lineage.stats()
        economy = self.ledger.summary()
        environment = self.detect_environment()
        inventory = self.inventory_files()
        awareness = {
            "timestamp_utc": _now(),
            "engine": f"micelio-{self.VERSION}",
            "identidad": {
                "colony_id": state.get("colony_id"),
                "genoma_id": (state.get("virtual_spores") or [{}])[0].get("genome", {}).get("id"),
                "generacion_maxima_colonia": state.get("generation"),
                "ciclos": state.get("cycles"),
                "decisions": state.get("last_decision"),
            },
            "entorno": environment,
            "inventario_arquitectura": inventory,
            "evaluacion": {
                "modo": "determinista_por_desempeno",
                "best": best_eval,
                "tareas": self._task_averages(state),
            },
            "estado_colonia": {
                "ciclos": state.get("cycles"),
                "esporas_virtuales": len(state.get("virtual_spores", [])),
                "replicacion": SAFE_LIMITS["replication_mode"],
                "seleccion": selection.get("mode"),
                "candidatas_activas": len(selection.get("active_candidates", [])),
                "supervivientes": len(selection.get("survivors", [])),
                "extintas_total": state.get("extinct_total", 0),
                "diversidad_castas": selection.get("role_diversity", 0),
                "plaza_investigacion": selection.get("research_slot"),
            },
            "linaje": lineage_stats,
            "economia": economy["total"],
            "seguridad": {
                "limites": SAFE_LIMITS,
                "nota": "ReplicaciÃ³n virtual y seleccionada. Sin despliegue externo. "
                        "Las esporas extintas se archivan en linaje; no se destruye material.",
            },
            "siguiente_accion_recomendada":
                "Mantener presiÃ³n de selecciÃ³n, conservar diversidad de castas y registrar "
                "coste/ingreso de cada generaciÃ³n antes de automatizar mÃ¡s ciclos.",
        }
        selection_report = {
            "timestamp_utc": _now(),
            "phase": "fase_3_0_linaje_evaluacion_economia",
            "cycle": cycle_index,
            "decision": selection.get("mode"),
            "selection": selection,
            "lineage": lineage_stats,
            "economy": economy["total"],
            "safety": {
                "mode": SAFE_LIMITS["replication_mode"],
                "limits": SAFE_LIMITS,
                "external_deployment": "disabled_until_explicit_authorization",
            },
        }
        metrics = {
            "timestamp_utc": _now(),
            "colony_id": state.get("colony_id"),
            "cycle": cycle_index,
            "runtime": environment.get("runtime"),
            "mode": "offline_heuristic",
            "engine_version": self.VERSION,
            "fitness": best_eval,
            "best_score": selection.get("best_score", 0),
            "average_score": selection.get("average_score", 0),
            "selection_pressure": selection.get("selection_pressure", 0),
            "virtual_spores": len(state.get("virtual_spores", [])),
            "active_candidates": len(selection.get("active_candidates", [])),
            "survivors": len(selection.get("survivors", [])),
            "extinct_total": state.get("extinct_total", 0),
            "children_created": (state.get("history") or [{}])[-1].get("children_created", 0),
            "generation": state.get("generation"),
            "replication_mode": SAFE_LIMITS["replication_mode"],
            "selection_mode": selection.get("mode"),
            "last_decision": state.get("last_decision"),
            "roles_summary": state.get("roles_summary", {}),
            "diversity": state.get("diversity"),
            "lineage": lineage_stats,
            "economy": economy["total"],
            "resources": state.get("resources"),
            "communication": state.get("communication"),
            "history": state.get("history", [])[-30:],
            "charts": {"episodes": episodes},
        }
        for path, data in [
            (self.report_file, awareness),
            (self.selection_report_file, selection_report),
            (self.metrics_file, metrics),
            (os.path.join(self.output_dir, "lineage.json"), {"stats": lineage_stats,
                                                             "tree": self.lineage.public_tree(60)}),
            (os.path.join(self.output_dir, "economy.json"), economy),
            (os.path.join(self.output_dir, "resources.json"), self.resources.summary()),
            (os.path.join(self.output_dir, "communication.json"),
             {"totals": dict(self.bus.state["totals"]),
              "channels": dict(self.bus.state["channels"]),
              "recent": self.bus.history(40)}),
        ]:
            self.write_json(path, data)
        self.write_json(os.path.join(self.dashboard_data_dir, "lineage.json"),
                        {"stats": lineage_stats, "tree": self.lineage.public_tree(60)})
        self.write_json(os.path.join(self.dashboard_data_dir, "economy.json"), economy)
        self.write_json(os.path.join(self.dashboard_data_dir, "resources.json"),
                        self.resources.summary())
        self.write_json(os.path.join(self.dashboard_data_dir, "communication.json"),
                        {"totals": dict(self.bus.state["totals"]),
                         "channels": dict(self.bus.state["channels"]),
                         "recent": self.bus.history(40)})
        self.mirror_dashboard_data(metrics, selection_report, awareness, episodes)

    # -------------------------------------------------------------- estado
    def import_state(self, source_path):
        """Adopta un estado de colonia existente (p. ej. el de la colonia 001 viva)."""
        import shutil
        backup_dir = os.path.join(self.memory_dir, "backups")
        os.makedirs(backup_dir, exist_ok=True)
        if os.path.exists(self.state_file):
            stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
            shutil.copy2(self.state_file, os.path.join(backup_dir, f"colony_state-{stamp}.json"))
        shutil.copy2(source_path, self.state_file)
        state = self.load_state()
        state.setdefault("virtual_spores", [])
        state.setdefault("selection", {})
        self.save_state(state)
        registered = self._sync_lineage(state)
        return {"imported_from": source_path, "spores": len(state.get("virtual_spores", [])),
                "cycles": state.get("cycles"), "generation": state.get("generation"),
                "registered_in_lineage": registered}

    def status_summary(self):
        state = self.load_state()
        selection = state.get("selection", {}) or {}
        return {
            "colony_id": state.get("colony_id"),
            "engine_version": self.VERSION,
            "cycles": state.get("cycles"),
            "generation": state.get("generation"),
            "spores": len(state.get("virtual_spores", [])),
            "extinct_total": state.get("extinct_total"),
            "selection": {
                "mode": selection.get("mode"),
                "best_score": selection.get("best_score"),
                "average_score": selection.get("average_score"),
                "survivors": len(selection.get("survivors", [])),
                "active_candidates": len(selection.get("active_candidates", [])),
                "role_diversity": selection.get("role_diversity"),
                "research_slot": selection.get("research_slot"),
            },
            "roles": state.get("diversity", {}).get("roles"),
            "lineage": self.lineage.stats(),
            "economy": self.ledger.summary()["total"],
            "resources": {"available": round(self.resources.available(), 4),
                          "capacity": self.resources.capacity,
                          "scarcity": bool((state.get("resources") or {}).get("scarcity"))},
            "communication": dict(self.bus.state["totals"]),
            "history_tail": (state.get("history") or [])[-5:],
        }

