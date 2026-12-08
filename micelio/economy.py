"""Contabilidad económica por unidad y generación (MICELIO v3).

Registra, por espora/unidad:

- coste de existencia (ciclo de vida),
- consumo de inferencia (tokens de entrada/salida y su coste estimado),
- recursos utilizados (cpu_ms, disco),
- ingresos atribuibles (US$),
- contribución a otras unidades (0..1 documentada),
- valor acumulado de sus capacidades (US$, valor de investigación, no facturado).

El registro es append-only en JSONL; los resúmenes se calculan al vuelo.
"""

import json
import os
from datetime import datetime, timezone


# Precios de referencia en US$ por 1M de tokens. Son ESTIMACIONES configurables;
# la fuente de verdad es la factura del proveedor. Local = 0 monetario.
DEFAULT_PRICES = {
    ("local", "offline-heuristic"): {"input": 0.0, "output": 0.0},
    ("github_models", "openai/gpt-4o-mini"): {"input": 0.15, "output": 0.60},
    ("deepseek", "deepseek-chat"): {"input": 0.27, "output": 1.10},
}


def _now():
    return datetime.now(timezone.utc).isoformat()


class Ledger:
    """Libro mayor de la colonia. Una línea JSON por evento económico."""

    def __init__(self, path, prices=None):
        self.path = path
        self.prices = dict(DEFAULT_PRICES)
        if prices:
            self.prices.update(prices)
        self.records = self._load()

    def _load(self):
        if not os.path.exists(self.path):
            return []
        records = []
        with open(self.path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
        return records

    def _append(self, record):
        directory = os.path.dirname(self.path) or "."
        os.makedirs(directory, exist_ok=True)
        record.setdefault("ts", _now())
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        self.records.append(record)
        return record

    # ------------------------------------------------------------- precios
    def estimate_cents(self, provider, model, tokens_in=0, tokens_out=0):
        price = self.prices.get((provider, model)) or self.prices.get((provider, ""))
        if not price:
            return 0.0
        usd = (tokens_in / 1_000_000.0) * price["input"] + \
              (tokens_out / 1_000_000.0) * price["output"]
        return round(usd * 100.0, 6)

    # ------------------------------------------------------------ registros
    def record(self, unit_id, generation, kind, *, cost_cents=0.0,
               tokens_in=0, tokens_out=0, cpu_ms=0.0, disk_kb=0.0,
               revenue_usd=0.0, contribution=0.0, capability_value_usd=0.0,
               provider=None, model=None, estimated=False, note="", extra=None):
        payload = {
            "unit_id": unit_id,
            "generation": int(generation),
            "kind": kind,
            "cost_cents": round(float(cost_cents), 6),
            "tokens_in": int(tokens_in),
            "tokens_out": int(tokens_out),
            "cpu_ms": round(float(cpu_ms), 3),
            "disk_kb": round(float(disk_kb), 3),
            "revenue_usd": round(float(revenue_usd), 6),
            "contribution": round(float(contribution), 6),
            "capability_value_usd": round(float(capability_value_usd), 6),
            "provider": provider,
            "model": model,
            "estimated": bool(estimated),
            "note": note,
        }
        if extra:
            payload["extra"] = extra
        return self._append(payload)

    def existence(self, unit_id, generation, cents=0.5, note="coste de existencia del ciclo"):
        return self.record(unit_id, generation, "existencia", cost_cents=cents,
                           estimated=True, note=note)

    def inference(self, unit_id, generation, *, provider, model, tokens_in=0,
                  tokens_out=0, cpu_ms=0.0, cost_cents=None, note=""):
        if cost_cents is None:
            cost_cents = self.estimate_cents(provider, model, tokens_in, tokens_out)
        return self.record(
            unit_id, generation, "inferencia", cost_cents=cost_cents,
            tokens_in=tokens_in, tokens_out=tokens_out, cpu_ms=cpu_ms,
            provider=provider, model=model, estimated=provider != "local",
            note=note or "consumo de inferencia",
        )

    def evaluation(self, unit_id, generation, *, score, cpu_ms=0.0, note=""):
        return self.record(unit_id, generation, "evaluacion", cpu_ms=cpu_ms,
                           contribution=0.0, note=note or f"evaluacion score={score}",
                           extra={"score": round(float(score), 6)})

    def revenue(self, unit_id, generation, usd, note="ingreso atribuible"):
        return self.record(unit_id, generation, "ingreso", revenue_usd=usd, note=note)

    def contribute(self, unit_id, generation, value, note="contribución a otras unidades"):
        return self.record(unit_id, generation, "contribucion", contribution=value, note=note)

    def capability_value(self, unit_id, generation, usd, note="valor de capacidad (investigación)"):
        return self.record(unit_id, generation, "capacidad", capability_value_usd=usd, note=note)

    def resource(self, unit_id, generation, *, energy, note="consumo de energía"):
        return self.record(unit_id, generation, "recurso", estimated=True,
                           note=note, extra={"energia": round(float(energy), 4)})

    # ------------------------------------------------------------- resumen
    @staticmethod
    def _zero():
        return {
            "records": 0, "units": set(), "cost_cents": 0.0, "tokens_in": 0,
            "tokens_out": 0, "cpu_ms": 0.0, "revenue_usd": 0.0,
            "contribution": 0.0, "capability_value_usd": 0.0,
        }

    @staticmethod
    def _accumulate(bucket, record):
        bucket["records"] += 1
        bucket["units"].add(record["unit_id"])
        bucket["cost_cents"] += record.get("cost_cents", 0)
        bucket["tokens_in"] += record.get("tokens_in", 0)
        bucket["tokens_out"] += record.get("tokens_out", 0)
        bucket["cpu_ms"] += record.get("cpu_ms", 0)
        bucket["revenue_usd"] += record.get("revenue_usd", 0)
        bucket["contribution"] += record.get("contribution", 0)
        bucket["capability_value_usd"] += record.get("capability_value_usd", 0)

    @staticmethod
    def _finish(bucket):
        bucket["units"] = len(bucket["units"])
        bucket["net_usd"] = round(bucket["revenue_usd"] - bucket["cost_cents"] / 100.0, 6)
        for key in ("cost_cents", "cpu_ms", "revenue_usd"):
            bucket[key] = round(bucket[key], 6)
        return bucket

    def summary(self):
        total = self._zero()
        by_generation, by_kind, by_unit = {}, {}, {}
        for record in self.records:
            self._accumulate(total, record)
            self._accumulate(by_generation.setdefault(record["generation"], self._zero()), record)
            self._accumulate(by_kind.setdefault(record["kind"], self._zero()), record)
            self._accumulate(by_unit.setdefault(record["unit_id"], self._zero()), record)
        return {
            "total": self._finish(total),
            "by_generation": {gen: self._finish(b) for gen, b in sorted(by_generation.items())},
            "by_kind": {kind: self._finish(b) for kind, b in sorted(by_kind.items())},
            "by_unit": {unit: self._finish(b) for unit, b in sorted(by_unit.items())},
        }

    def generation_view(self, generation):
        return self.summary()["by_generation"].get(int(generation), self._finish(self._zero()))

    def public_view(self, limit=40):
        summary = self.summary()
        recent = [
            {k: r.get(k) for k in (
                "ts", "unit_id", "generation", "kind", "cost_cents", "tokens_in",
                "tokens_out", "revenue_usd", "contribution", "capability_value_usd",
                "provider", "model", "estimated", "note")}
            for r in self.records[-limit:]
        ]
        return {"summary": summary, "recent": recent}
