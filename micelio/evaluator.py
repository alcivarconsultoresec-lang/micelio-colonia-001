"""EvaluaciÃ³n objetiva y determinista del desempeÃ±o de una espora (MICELIO v3).

MotivaciÃ³n: en la colonia original el ``fitness`` dependÃ­a del *modo del proveedor*
de IA (``github_models`` sumaba 0.30, ``local_fallback`` 0.05). Eso mide
disponibilidad de infraestructura, no aptitud. AquÃ­ la espora se evalÃºa en
entornos simulados con semillas fijas: cualquier diferencia de puntuaciÃ³n se debe
a su estrategia genÃ©tica, no al azar ni al proveedor.

Tareas (deterministas y sin red):

- ``bandido``: explotaciÃ³n vs exploraciÃ³n con 6 brazos y 24 tiradas.
- ``estabilidad``: seguimiento de seÃ±al ruidosa con tasa de aprendizaje.
- ``planificacion``: cobertura de un plan con presupuesto, segÃºn exploraciÃ³n/temperatura.
- ``cooperacion``: reparto de recursos de la colonia segÃºn el recurso disponible.

Las capacidades heredadas aÃ±aden una ventaja pequeÃ±a y medida en la tarea
correspondiente, de modo que la herencia tiene efecto observable.
"""

import hashlib
import json
import math
import random


TASK_WEIGHTS = {
    "bandido": 1.0,
    "estabilidad": 1.0,
    "planificacion": 1.0,
    "cooperacion": 1.0,
}

# capacidad -> (tarea, bono mÃ¡ximo)
CAPABILITY_EFFECTS = {
    "exploracion": ("bandido", 0.04),
    "estabilidad": ("estabilidad", 0.05),
    "planificacion": ("planificacion", 0.05),
    "cooperacion": ("cooperacion", 0.05),
    "memoria": ("estabilidad", 0.02),
    "cognicion": ("planificacion", 0.03),
}

CAPABILITY_POOL = list(CAPABILITY_EFFECTS)

# Umbral de desempeÃ±o por tarea para desbloquear su capacidad.
CAPABILITY_THRESHOLDS = {
    "bandido": 0.74,
    "estabilidad": 0.78,
    "planificacion": 0.80,
    "cooperacion": 0.86,
}

# La tarea superada se convierte en esta capacidad del genoma.
ACQUISITION_MAP = {
    "bandido": "exploracion",
    "estabilidad": "estabilidad",
    "planificacion": "planificacion",
    "cooperacion": "cooperacion",
}

MAX_SCORE = 0.99
MIN_SCORE = 0.01


def _seed(genome, task):
    payload = json.dumps(genome, sort_keys=True, ensure_ascii=False) + "|" + task
    return int(hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16], 16)


def _clamp(value, low=MIN_SCORE, high=MAX_SCORE):
    return round(max(low, min(high, float(value))), 6)


def _strategy(genome):
    strategy = genome.get("estrategia", {}) or {}
    return {
        "temperatura": float(strategy.get("temperatura", 0.7) or 0.7),
        "exploracion": float(strategy.get("exploracion", 0.3) or 0.3),
        "tasa_mutacion": float(strategy.get("tasa_mutacion", 0.1) or 0.1),
    }


def _capabilities(genome, extra=None):
    capabilities = set(genome.get("capacidades", []) or [])
    capabilities.update(extra or [])
    return capabilities


def task_bandido(genome, capabilities, salt=0):
    strategy = _strategy(genome)
    rng = random.Random(_seed({"task": "bandido"}, "fixed-instance") + salt * 7919)
    arm_means = [0.90, 0.72, 0.55, 0.42, 0.30, 0.22]
    pulls = 24
    counts = [0] * len(arm_means)
    rewards = [0.0] * len(arm_means)
    total = 0.0
    for _ in range(pulls):
        epsilon = strategy["exploracion"]
        if rng.random() < epsilon:
            arm = rng.randrange(len(arm_means))
        else:
            stats = [((rewards[i] + 1.0) / (counts[i] + 2.0)) for i in range(len(arm_means))]
            logits = [stat / max(0.05, strategy["temperatura"]) for stat in stats]
            floor = max(logits)
            weights = [math.exp(logit - floor) for logit in logits]
            pick = rng.random() * sum(weights)
            arm = len(weights) - 1
            for index, weight in enumerate(weights):
                pick -= weight
                if pick <= 0:
                    arm = index
                    break
        reward = 1.0 if rng.random() < arm_means[arm] else 0.0
        counts[arm] += 1
        rewards[arm] += reward
        total += reward
    ideal = arm_means[0] * pulls
    normalized = total / ideal
    bonus = CAPABILITY_EFFECTS["exploracion"][1] if "exploracion" in capabilities else 0.0
    return _clamp(normalized + bonus), {"recompensa": total, "ideal": ideal,
                                        "tiradas": pulls, "brazos": len(arm_means)}


def task_estabilidad(genome, capabilities, salt=0):
    strategy = _strategy(genome)
    rng = random.Random(1234 + salt * 7919)
    signal, estimate, error = 50.0, 50.0, 0.0
    learning = 0.02 + 0.6 * strategy["exploracion"] + 0.3 * strategy["tasa_mutacion"]
    for _ in range(120):
        signal += rng.uniform(-4.0, 4.0)
        estimate += learning * (signal - estimate)
        error += abs(signal - estimate)
    normalized = max(0.0, 1.0 - error / (120 * 8.0))
    bonus = CAPABILITY_EFFECTS["estabilidad"][1] if "estabilidad" in capabilities else 0.0
    bonus += CAPABILITY_EFFECTS["memoria"][1] if "memoria" in capabilities else 0.0
    return _clamp(normalized + bonus), {"error_medio": round(error / 120.0, 4),
                                        "learning_rate": round(learning, 4)}


def _greedy_value(options, budget, order):
    spent, gained = 0, 0
    ranked = sorted(order, key=lambda index: options[index]["value"] / options[index]["cost"],
                    reverse=True)
    for index in ranked:
        option = options[index]
        if spent + option["cost"] <= budget:
            spent += option["cost"]
            gained += option["value"]
    return gained


def task_planificacion(genome, capabilities, salt=0):
    strategy = _strategy(genome)
    rng = random.Random(4321 + salt * 7919)
    options = [{"cost": rng.randint(2, 9), "value": rng.randint(3, 10)} for _ in range(10)]
    budget = 14
    ideal = _greedy_value(options, budget, range(len(options)))
    evaluated = max(2, min(len(options), int(round(2 + strategy["exploracion"] * 8))))
    noise = max(0.0, strategy["temperatura"] - 0.35)
    ranked = []
    for index in range(evaluated):
        ratio = options[index]["value"] / options[index]["cost"]
        ranked.append((ratio + rng.uniform(-noise, noise), index))
    ranked.sort(reverse=True)
    order = [index for _, index in ranked]
    gained = _greedy_value(options, budget, order)
    normalized = gained / ideal if ideal else 0.0
    bonus = CAPABILITY_EFFECTS["planificacion"][1] if "planificacion" in capabilities else 0.0
    bonus += CAPABILITY_EFFECTS["cognicion"][1] if "cognicion" in capabilities else 0.0
    return _clamp(normalized + bonus), {"ganancia": gained, "ideal": ideal,
                                        "opciones_evaluadas": evaluated, "presupuesto": budget}


def task_cooperacion(genome, capabilities, salt=0):
    strategy = _strategy(genome)
    # La colonia necesita 0.25 de los recursos para el tejido crÃ­tico.
    share = max(0.0, min(0.95, 0.45 + (strategy["exploracion"] - 0.5) * 0.8))
    deviation = abs(share - 0.25)
    normalized = max(0.0, 1.0 - deviation / 0.65)
    erratic = abs(strategy["temperatura"] - 0.6) * 0.10
    core = max(0.0, normalized - erratic)
    bonus = CAPABILITY_EFFECTS["cooperacion"][1] if "cooperacion" in capabilities else 0.0
    return _clamp(core + bonus), {"share": round(share, 4), "necesario": 0.25,
                                  "desviacion": round(deviation, 4)}


TASKS = {
    "bandido": task_bandido,
    "estabilidad": task_estabilidad,
    "planificacion": task_planificacion,
    "cooperacion": task_cooperacion,
}


class SporeEvaluator:
    """EvalÃºa genomas en tareas deterministas y detecta capacidades adquiridas."""

    version = "3.1"

    def __init__(self, salt=0):
        # salt distingue el conjunto de desarrollo del de validacion (holdout).
        self.salt = int(salt)

    def evaluate(self, genome, capabilities=None):
        capabilities = _capabilities(genome, capabilities)
        results = {}
        weighted = 0.0
        weight_sum = 0.0
        for name, task in TASKS.items():
            score, detail = task(genome, capabilities, self.salt)
            results[name] = {"score": round(score, 6), "detail": detail}
            weight = TASK_WEIGHTS[name]
            weighted += score * weight
            weight_sum += weight
        score = round(weighted / weight_sum, 6) if weight_sum else MIN_SCORE
        acquired = self.acquired_capabilities(results)
        return {
            "score": _clamp(score),
            "tasks": results,
            "capabilities_used": sorted(capabilities),
            "acquired": acquired,
            "evaluator": f"micelio-evaluator-{self.version}",
            "deterministic": True,
        }

    @staticmethod
    def acquired_capabilities(results):
        """Una tarea superada con su umbral desbloquea su capacidad."""
        acquired = []
        for name, payload in results.items():
            threshold = CAPABILITY_THRESHOLDS.get(name)
            if threshold is not None and payload["score"] >= threshold:
                acquired.append(ACQUISITION_MAP.get(name, name))
        return sorted(acquired)

