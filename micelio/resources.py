"""DistribuciÃ³n de recursos y energÃ­a de la colonia MICELIO (v3).

La colonia 001 trataba la ``energia`` como un nÃºmero decorativo (siempre 100).
AquÃ­ hay un **pool finito** que:

- se reparte por casta, desempeÃ±o y seÃ±ales (presiÃ³n ambiental),
- se consume al reproducirse (cada espora hija cuesta energÃ­a),
- se regenera por ciclo,
- dispara alertas de escasez (el bus de comunicaciÃ³n las reparte),
- se registra en el libro mayor (tokens, energÃ­a y coste).

No mata esporas por falta de recursos: reduce la reproducciÃ³n y deja constancia.
"""

import json
import os
import tempfile
from .persistence import replace_with_retry
from datetime import datetime, timezone


def _now():
    return datetime.now(timezone.utc).isoformat()


def _atomic_write_json(path, data):
    directory = os.path.dirname(path) or "."
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=directory, prefix=".res-", suffix=".tmp", text=True)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        replace_with_retry(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


class ResourcePool:
    """Pool energÃ©tico persistente de la colonia."""

    VERSION = "3.0"
    ROLE_WEIGHTS = {
        "exploradora": 1.25,
        "colonizadora": 1.15,
        "arquitecta": 1.10,
        "analista": 1.00,
        "estabilizadora": 0.90,
    }
    STARVATION_THRESHOLD = 0.60

    def __init__(self, memory_dir, *, capacity=120.0, regen=30.0, child_cost=6.0):
        self.memory_dir = memory_dir
        self.path = os.path.join(memory_dir, "resources.json")
        self.capacity = float(capacity)
        self.regen = float(regen)
        self.child_cost = float(child_cost)
        self.state = self._load()

    def _load(self):
        if os.path.exists(self.path):
            with open(self.path, "r", encoding="utf-8") as fh:
                state = json.load(fh)
        else:
            state = {}
        state.setdefault("version", self.VERSION)
        state.setdefault("cycle", 0)
        state.setdefault("available", self.capacity)
        state.setdefault("capacity", self.capacity)
        state.setdefault("regen", self.regen)
        state.setdefault("child_cost", self.child_cost)
        state.setdefault("allocations", {})
        state.setdefault("history", [])
        state.setdefault("totals", {"allocated": 0.0, "consumed": 0.0,
                                    "regen": 0.0, "scarcity_cycles": 0})
        return state

    def save(self):
        _atomic_write_json(self.path, self.state)

    # --------------------------------------------------------------- energÃ­a
    def regenerate(self):
        before = float(self.state["available"])
        self.state["available"] = round(min(self.capacity, before + self.regen), 4)
        gained = round(self.state["available"] - before, 4)
        self.state["totals"]["regen"] = round(self.state["totals"]["regen"] + gained, 4)
        return gained

    def available(self):
        return float(self.state.get("available", 0.0))

    def children_affordable(self, wanted):
        return int(max(0, min(int(wanted), int(self.available() // self.child_cost))))

    def distribute(self, spores, cycle, *, pressure=0.0):
        """Reparte la energÃ­a disponible entre las esporas y devuelve el resumen."""
        self.regenerate()
        self.state["cycle"] = int(cycle)
        available = self.available()
        weights = {}
        for spore in spores:
            sid = spore.get("spore_id")
            role = spore.get("role") or "analista"
            evaluation = (spore.get("evaluation") or {}).get("score")
            score_factor = 0.5 + float(evaluation if evaluation is not None
                                       else spore.get("selection_score") or 0.5)
            weight = self.ROLE_WEIGHTS.get(role, 1.0) * score_factor * (1.0 + float(pressure))
            weights[sid] = max(0.05, weight)
        total_weight = sum(weights.values()) or 1.0
        allocations = {}
        starved = []
        for sid, weight in weights.items():
            share = round(available * (weight / total_weight), 4)
            allocations[sid] = share
            if share < self.STARVATION_THRESHOLD:
                starved.append(sid)
        self.state["allocations"] = allocations
        self.state["totals"]["allocated"] = round(self.state["totals"]["allocated"] + available, 4)
        if starved:
            self.state["totals"]["scarcity_cycles"] += 1
        summary = {
            "cycle": int(cycle),
            "available": round(available, 4),
            "capacity": self.capacity,
            "child_cost": self.child_cost,
            "children_affordable": self.children_affordable(3),
            "allocated": len(allocations),
            "starved": starved,
            "scarcity": bool(starved),
            "pressure": round(float(pressure), 4),
        }
        self.state["history"].append(summary)
        self.state["history"] = self.state["history"][-200:]
        self.save()
        return summary

    def consume(self, amount, *, note=""):
        amount = max(0.0, float(amount))
        self.state["available"] = round(max(0.0, self.available() - amount), 4)
        self.state["totals"]["consumed"] = round(self.state["totals"]["consumed"] + amount, 4)
        self.save()
        return {"amount": round(amount, 4), "available": round(self.available(), 4),
                "note": note}

    def allocation_for(self, spore_id):
        return float(self.state.get("allocations", {}).get(spore_id, 0.0))

    def summary(self):
        return {
            "engine": f"micelio-resources-{self.VERSION}",
            "cycle": self.state.get("cycle"),
            "available": round(self.available(), 4),
            "capacity": self.capacity,
            "child_cost": self.child_cost,
            "totals": self.state.get("totals"),
            "allocations": dict(list(self.state.get("allocations", {}).items())[:40]),
            "history_tail": self.state.get("history", [])[-5:],
        }

