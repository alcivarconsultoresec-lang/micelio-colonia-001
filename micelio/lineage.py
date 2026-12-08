"""Registro de linajes, generaciones y herencia de capacidades (MICELIO v3).

Formato persistente (JSON, escritura atÃ³mica):

    {
      "version": "3.0",
      "nodes": {"<spore_id>": {...}},
      "edges": [{"parent": "<id>", "child": "<id>"}]
    }

El registro es append-only en la prÃ¡ctica: los nodos se crean al nacer la espora
y sÃ³lo se actualizan campos de resultado (score, economÃ­a, estado).
"""

import hashlib
import json
import os
import tempfile
from .persistence import replace_with_retry
from datetime import datetime, timezone


def _now():
    return datetime.now(timezone.utc).isoformat()


def _hash_genome(genome):
    payload = json.dumps(genome, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _atomic_write_json(path, data):
    directory = os.path.dirname(path) or "."
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=directory, prefix=".lineage-", suffix=".tmp", text=True)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        replace_with_retry(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


class Lineage:
    """Linaje de la colonia: padres, hijos, capacidades heredadas y profundidad."""

    VERSION = "3.0"

    def __init__(self, path):
        self.path = path
        self.data = self._load()

    # ------------------------------------------------------------------ base
    def _load(self):
        if os.path.exists(self.path):
            with open(self.path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        else:
            data = {}
        data.setdefault("version", self.VERSION)
        data.setdefault("nodes", {})
        data.setdefault("edges", [])
        return data

    def save(self):
        self.data["version"] = self.VERSION
        _atomic_write_json(self.path, self.data)

    # ------------------------------------------------------------- registro
    def register(self, spore, *, cycle=None, role=None, mutation=None,
                 evaluation=None, economic=None):
        """Registra (o actualiza) la espora y su arista con el padre."""
        genome = spore.get("genome", {}) or {}
        sid = spore.get("spore_id") or genome.get("id")
        if not sid:
            raise ValueError("spore sin spore_id ni genome.id")
        parent = spore.get("parent_id")
        generation = int(spore.get("generation") or genome.get("generacion") or 1)
        node = self.data["nodes"].get(sid, {})
        node.update({
            "spore_id": sid,
            "parent_id": parent,
            "generation": generation,
            "genome_hash": spore.get("genome_hash") or _hash_genome(genome),
            "capabilities": list(genome.get("capacidades", []) or []),
            "specialty": genome.get("especialidad"),
            "objective": genome.get("objetivo"),
            "role": role or spore.get("role") or genome.get("rol_evolutivo"),
            "status": spore.get("status"),
            "selection_score": spore.get("selection_score"),
            "born_cycle": cycle if cycle is not None else spore.get("born_cycle"),
            "created_at": node.get("created_at") or spore.get("created_at") or _now(),
            "placeholder": False,
        })
        if evaluation is not None:
            node["evaluation"] = evaluation
        if mutation is not None:
            node["mutation"] = mutation
        if economic is not None:
            node["economic"] = economic
        node["capabilities"] = self._merge_capabilities(
            node["capabilities"],
            genome.get("memoria", {}).get("capacidades_adquiridas", []),
        )
        self.data["nodes"][sid] = node

        if parent and parent != sid:
            if parent not in self.data["nodes"]:
                self.data["nodes"][parent] = {
                    "spore_id": parent,
                    "parent_id": None,
                    "generation": max(0, generation - 1),
                    "capabilities": [],
                    "placeholder": True,
                    "created_at": _now(),
                }
            edge = {"parent": parent, "child": sid}
            if edge not in self.data["edges"]:
                self.data["edges"].append(edge)
        self.save()
        return node

    def update(self, spore_id, **fields):
        node = self.data["nodes"].get(spore_id)
        if node is None:
            raise KeyError(spore_id)
        node.update(fields)
        self.save()
        return node

    def node(self, spore_id):
        return self.data["nodes"].get(spore_id)

    # ----------------------------------------------------------- herencia
    @staticmethod
    def _merge_capabilities(*lists):
        seen, merged = set(), []
        for items in lists:
            for item in items or []:
                token = str(item)
                if token and token not in seen:
                    seen.add(token)
                    merged.append(token)
        return merged

    def ancestors(self, spore_id):
        """Cadena de ancestros, del mÃ¡s antiguo al padre directo."""
        chain, seen, current = [], set(), spore_id
        while True:
            node = self.data["nodes"].get(current)
            if not node:
                break
            parent = node.get("parent_id")
            if not parent or parent in seen or parent not in self.data["nodes"]:
                break
            seen.add(parent)
            chain.append(parent)
            current = parent
        chain.reverse()
        return chain

    def lineage_depth(self, spore_id):
        return len(self.ancestors(spore_id))

    def inherited_capabilities(self, spore_id):
        """Capacidades presentes en cualquier ancestro del linaje (sin el propio nodo)."""
        capabilities = []
        for ancestor in self.ancestors(spore_id):
            capabilities = self._merge_capabilities(
                capabilities, self.data["nodes"][ancestor].get("capabilities", []))
        return capabilities

    def capabilities_of(self, spore_id):
        node = self.data["nodes"].get(spore_id, {})
        return self._merge_capabilities(
            self.inherited_capabilities(spore_id), node.get("capabilities", []))

    # -------------------------------------------------------------- informes
    def children_count(self):
        counts = {}
        for edge in self.data["edges"]:
            counts[edge["parent"]] = counts.get(edge["parent"], 0) + 1
        return counts

    def stats(self):
        nodes = self.data["nodes"]
        real = [n for n in nodes.values() if not n.get("placeholder")]
        generations = [int(n.get("generation", 0) or 0) for n in real]
        children = self.children_count()
        deepest = max(real, key=lambda n: self.lineage_depth(n["spore_id"])) if real else None
        capability_counts = {}
        for n in real:
            for capability in n.get("capabilities", []):
                capability_counts[capability] = capability_counts.get(capability, 0) + 1
        return {
            "version": self.VERSION,
            "nodes": len(real),
            "placeholders": len(nodes) - len(real),
            "edges": len(self.data["edges"]),
            "max_generation": max(generations) if generations else 0,
            "max_depth": self.lineage_depth(deepest["spore_id"]) if deepest else 0,
            "deepest_spore": deepest["spore_id"] if deepest else None,
            "branching": {
                "max_children": max(children.values()) if children else 0,
                "parents": len(children),
            },
            "capability_frequency": capability_counts,
            "capabilities_distinct": len(capability_counts),
        }

    def public_tree(self, limit=40):
        """Ãrbol plano ordenado por generaciÃ³n y score, apto para dashboard."""
        rows = []
        for node in self.data["nodes"].values():
            if node.get("placeholder"):
                continue
            rows.append({
                "spore_id": node["spore_id"],
                "parent_id": node.get("parent_id"),
                "generation": node.get("generation"),
                "role": node.get("role"),
                "capabilities": node.get("capabilities", []),
                "score": node.get("selection_score"),
                "status": node.get("status"),
                "depth": self.lineage_depth(node["spore_id"]),
            })
        rows.sort(key=lambda item: (-(item["generation"] or 0), -(item["score"] or 0)))
        return rows[:limit]

