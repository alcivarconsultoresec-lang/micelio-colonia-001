"""Evolución de esporas con inteligencia externa real (MICELIO v4).

Qué demuestra este módulo, y qué no:

* **Sí** demuestra el bucle completo con una señal de calidad *externa*: el genoma
  cambia cómo se le pide la respuesta al modelo (estilo, temperatura, longitud),
  el modelo responde, un grader determinista puntúa la respuesta y esa nota —no
  la disponibilidad del proveedor— decide qué espora se reproduce.
* **No** demuestra inteligencia general: el banco tiene 13 ítems y el genoma
  controla 3 parámetros. Es un instrumento de medida, no un producto.

Reglas económicas aplicadas: solo modelos gratuitos de OpenRouter, con respaldo
entre modelos; si no hay ninguno disponible, la espora queda ``degraded`` y el
ciclo continúa sin gastar nada.

Uso::

    python -m micelio.llm_evolution --generations 2 --population 3 --seed 7
"""

import argparse
import hashlib
import json
import os
import random
import time

from . import openrouter, real_tasks
from .persistence import atomic_write_json, read_json

STYLES = ("directo", "paso_a_paso", "json_estricto", "contrato_estricto")

STYLE_PREFIX = {
    "directo": "Responde de forma concisa y directa.\n\n",
    "paso_a_paso": "Piensa cada problema paso a paso, pero devuelve únicamente el JSON final.\n\n",
    "json_estricto": "Devuelve EXCLUSIVAMENTE JSON válido. Sin markdown, sin comentarios, sin texto fuera del objeto.\n\n",
    "contrato_estricto": (
        "CONTRATO DE SALIDA: objeto JSON con las claves aritmetica (lista de enteros), "
        "extraccion (lista de objetos con pedido, unidades, precio) y clasificacion "
        "(lista de etiquetas). Cualquier texto adicional invalida la respuesta.\n\n"
    ),
}


def _clamp(value, low, high):
    return max(low, min(high, value))


def new_genome(rng, generation=1, parent=None):
    if parent is None:
        strategy = {
            "estilo": rng.choice(STYLES),
            "temperatura": round(rng.uniform(0.0, 0.7), 2),
            "max_tokens": rng.choice([400, 600, 800]),
        }
        genome_id = "g_" + hashlib.sha256(
            ("%s|%s" % (generation, rng.random())).encode("utf-8")).hexdigest()[:8]
        return {"id": genome_id, "parent_id": None, "generation": generation, "estrategia": strategy}
    strategy = dict(parent["estrategia"])
    if rng.random() < 0.45:
        strategy["estilo"] = rng.choice(STYLES)
    strategy["temperatura"] = round(_clamp(strategy["temperatura"] + rng.uniform(-0.2, 0.2), 0.0, 1.0), 2)
    strategy["max_tokens"] = int(_clamp(strategy["max_tokens"] * rng.uniform(0.8, 1.4), 250, 1200))
    genome_id = "g_" + hashlib.sha256(
        ("%s|%s|%s" % (parent["id"], generation, rng.random())).encode("utf-8")).hexdigest()[:8]
    return {"id": genome_id, "parent_id": parent["id"], "generation": generation, "estrategia": strategy}


def build_prompt(genome, battery_prompt):
    strategy = genome["estrategia"]
    return STYLE_PREFIX[strategy["estilo"]] + battery_prompt


def evaluate(genome, seed, repo_dir=".", cache=None, cache_path=None):
    """Evalúa un genoma con el modelo gratuito. Devuelve dict con la evidencia."""
    battery, battery_prompt = real_tasks.build_battery(seed=seed)
    prompt = build_prompt(genome, battery_prompt)
    # La clave de caché incluye TODO lo que cambia la llamada al modelo. Si solo
    # se usara el prompt, dos genomas con distinta temperatura reutilizarían la
    # misma medición y la evolución sería una ilusión (defecto detectado al
    # ejecutar: tres genomas distintos compartían nota por este motivo).
    strategy = genome["estrategia"]
    fingerprint = "%s|temp=%.4f|max=%d" % (
        prompt, float(strategy["temperatura"]), int(strategy["max_tokens"]))
    cache_key = hashlib.sha256(fingerprint.encode("utf-8")).hexdigest()[:24]
    if cache and cache_key in cache:
        cached = dict(cache[cache_key])
        cached["cached"] = True
        return cached

    record = {
        "genoma_id": genome["id"],
        "estilo": genome["estrategia"]["estilo"],
        "temperatura": genome["estrategia"]["temperatura"],
        "max_tokens": genome["estrategia"]["max_tokens"],
        "seed": seed,
        "cache_key": cache_key,
        "degraded": False,
        "modelo": None,
        "latencia_ms": None,
        "tokens": {"prompt_tokens": 0, "completion_tokens": 0},
        "score": 0.0,
        "detalle": {},
        "error": None,
    }
    started = time.time()
    try:
        result = openrouter.chat_with_fallback(
            [{"role": "user", "content": prompt}],
            task="text",
            repo_dir=repo_dir,
            max_tokens=genome["estrategia"]["max_tokens"],
            temperature=genome["estrategia"]["temperatura"],
            attempts_limit=6,
        )
    except openrouter.ProviderError as error:
        record.update({
            "degraded": True,
            "error": str(error)[:400],
            "score": None,  # sin medición: no es lo mismo que un cero
            "latencia_ms": round((time.time() - started) * 1000, 1),
        })
        return record

    grading = real_tasks.grade(battery, result["texto"])
    record.update({
        "modelo": result["modelo"],
        "latencia_ms": result["latency_ms"],
        "tokens": result["usage"],
        "score": grading["score"],
        "detalle": grading.get("desglose", {}),
        "items_ok": grading.get("items_ok"),
        "items_total": grading.get("items_total"),
        "error": grading.get("error"),
        "degraded": bool(result.get("degraded")),
        "fallos_previos": result.get("attempts", []),
        "respuesta": result["texto"][:600],
    })
    if cache is not None:
        cache[cache_key] = record
        if cache_path:
            atomic_write_json(cache_path, cache)
    return record


def run(generations=2, population=3, seed=7, out_dir=".runs/llm", repo_dir="."):
    os.makedirs(out_dir, exist_ok=True)
    cache_path = os.path.join(out_dir, "cache.json")
    cache = read_json(cache_path, {}) or {}
    state_path = os.path.join(out_dir, "state.json")
    state = {"started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
             "seed": seed, "generations": [], "population_size": population}
    genomas = []
    rng = random.Random(seed)
    for _ in range(population):
        genomas.append(new_genome(rng, generation=1))

    for generation in range(1, generations + 1):
        print("== Generación %d ==" % generation, flush=True)
        evaluated = []
        for genome in genomas:
            record = evaluate(genome, seed, repo_dir=repo_dir, cache=cache, cache_path=cache_path)
            if record["score"] is None:
                # Límite transitorio del proveedor: un reintento antes de darlo por no medido.
                time.sleep(1.5)
                record = evaluate(genome, seed, repo_dir=repo_dir, cache=cache, cache_path=cache_path)
            record.update({"genoma": genome, "generacion": generation})
            evaluated.append(record)
            shown = "sin medir" if record["score"] is None else "%.3f" % record["score"]
            print("  %s estilo=%-17s temp=%.2f score=%s modelo=%s %.1fs %s" % (
                genome["id"], genome["estrategia"]["estilo"],
                genome["estrategia"]["temperatura"], shown,
                record.get("modelo") or "sin-modelo",
                (record.get("latencia_ms") or 0) / 1000.0,
                "(fallo de proveedor)" if record["score"] is None else "",
            ), flush=True)

        measured = [item for item in evaluated if item["score"] is not None]
        measured.sort(key=lambda item: item["score"], reverse=True)
        unmeasured = [item for item in evaluated if item["score"] is None]
        ordered = measured + unmeasured
        state["generations"].append({
            "generation": generation,
            "best": measured[0]["score"] if measured else None,
            "mean": round(sum(item["score"] for item in measured) / len(measured), 6) if measured else None,
            "measured": len(measured),
            "total": len(evaluated),
            "individuals": ordered,
        })
        if generation == generations:
            break
        if measured:
            parents = [item["genoma"] for item in measured[:max(1, len(measured) // 2)]]
        else:
            parents = [item["genoma"] for item in evaluated]
        genomas = []
        while len(genomas) < population:
            parent = rng.choice(parents)
            genomas.append(new_genome(rng, generation=generation + 1, parent=parent))

    state["finished_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    atomic_write_json(state_path, state)
    _write_evidence(out_dir, state)
    best = state["generations"][-1]["individuals"][0]
    measured = best["score"] is not None
    return {
        "state_json": state_path,
        "evidence_md": os.path.join(out_dir, "evidence.md"),
        "generaciones": len(state["generations"]),
        "best_score": best["score"],
        "best_medido": measured,
        "best_genoma": best["genoma"]["id"],
        "best_estilo": best["genoma"]["estrategia"]["estilo"],
        "modelo": best.get("modelo"),
    }


def _write_evidence(out_dir, state):
    lines = ["# Evolución con IA externa (OpenRouter, modelos gratuitos)", ""]
    lines.append("Semilla del banco: %s · Población: %s · Generaciones: %s" % (
        state["seed"], state["population_size"], len(state["generations"])))
    lines.append("")
    lines.append("| Gen | Genoma | Padre | Estilo | Temp | Gen final | Score | Modelo | Latencia | Degradado |")
    lines.append("|---|---|---|---|---|---|---|---|---|---|")
    for block in state["generations"]:
        for item in block["individuals"]:
            genome = item["genoma"]
            score = "sin medir" if item["score"] is None else "%.4f" % item["score"]
            lines.append("| %d | %s | %s | %s | %.2f | %d | %s | %s | %.1fs | %s |" % (
                block["generation"], genome["id"], genome.get("parent_id") or "-",
                genome["estrategia"]["estilo"], genome["estrategia"]["temperatura"],
                genome["generation"], score, item.get("modelo") or "-",
                (item.get("latencia_ms") or 0) / 1000.0, "sí" if item.get("degraded") else "no"))
        lines.append("")
    first = state["generations"][0]["best"]
    last = state["generations"][-1]["best"]
    if first is None or last is None:
        lines.append("**Sin medición completa:** algún proveedor no respondió. No se calcula delta.")
    else:
        lines.append("**Mejor de la primera generación:** %.4f · **Mejor de la última:** %.4f · **Delta:** %+.4f" % (
            first, last, last - first))
    lines.append("")
    lines.append("Nota de lectura: una celda «sin medir» significa fallo del proveedor, no una "
                 "respuesta incorrecta. Solo las celdas con nota son evidencia de calidad.")
    path = os.path.join(out_dir, "evidence.md")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Evolución de esporas con IA externa gratuita")
    parser.add_argument("--generations", type=int, default=2)
    parser.add_argument("--population", type=int, default=3)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--out", default=".runs/llm")
    args = parser.parse_args(argv)
    result = run(generations=args.generations, population=args.population,
                 seed=args.seed, out_dir=args.out)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
