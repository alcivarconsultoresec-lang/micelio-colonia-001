"""CLI operativa de MICELIO v3.

Uso (desde ``micelio/runtime`` o con esa carpeta en PYTHONPATH):

    python -m micelio.cli bench --workdir /ruta/colonia --generations 8
    python -m micelio.cli run --repo /ruta/colonia --cycles 3
    python -m micelio.cli status --repo /ruta/colonia
    python -m micelio.cli lineage --repo /ruta/colonia
    python -m micelio.cli economy --repo /ruta/colonia
    python -m micelio.cli import-live --repo /ruta/colonia --source estado.json
    python -m micelio.cli organism --repo /ruta/colonia
    python -m micelio.cli verify --repo /ruta/colonia
"""

import argparse
import json
import os
import shutil
import sys
from datetime import datetime, timezone

from .colony import ColonyEngine
from .evolution_engine import SAFE_LIMITS


MANAGED_DIRS = ("data", "memory", "output", "docs/data")


def _stamp():
    return datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")


def runtime_seed():
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(here, "data", "genoma_seed.json")


def prepare_repo(repo, reset=False):
    for sub in MANAGED_DIRS:
        os.makedirs(os.path.join(repo, sub), exist_ok=True)
    if reset:
        for sub in MANAGED_DIRS:
            directory = os.path.join(repo, sub)
            for entry in os.listdir(directory):
                target = os.path.join(directory, entry)
                if os.path.isdir(target):
                    shutil.rmtree(target)
                else:
                    os.remove(target)
    seed = os.path.join(repo, "data", "genoma.json")
    if reset or not os.path.exists(seed):
        shutil.copy2(runtime_seed(), seed)
    return os.path.abspath(repo)


def _json_print(payload):
    print(json.dumps(payload, ensure_ascii=False, indent=2))


# ---------------------------------------------------------------- comandos
def cmd_run(args):
    repo = prepare_repo(args.repo)
    engine = ColonyEngine(repo, prefer_local_ai=args.prefer_local_ai)
    history = []
    for _ in range(args.cycles):
        history.append(engine.run_generation())
    payload = {"repo": repo, "cycles": history, "status": engine.status_summary()}
    _json_print(payload)
    return 0


def cmd_bench(args):
    repo = prepare_repo(args.workdir, reset=True)
    engine = ColonyEngine(repo)
    history = [engine.run_generation() for _ in range(args.generations)]
    status = engine.status_summary()
    initial = history[0]["best_evaluation"]
    final = history[-1]["best_evaluation"]
    best_sequence = [item["best_evaluation"] for item in history]
    verdict = {
        "generations": len(history),
        "initial_best": initial,
        "final_best": final,
        "improvement": round(final - initial, 6),
        "improved": final > initial,
        "best_sequence": best_sequence,
        "max_generation_reached": status["generation"],
        "lineage": status["lineage"],
        "economy": status["economy"],
        "roles": status["roles"],
        "capabilities_pool": sorted({
            capability for spore in engine.load_state().get("virtual_spores", [])
            for capability in spore.get("genome", {}).get("capacidades", [])
        }),
    }
    evidence_dir = args.evidence_dir or os.path.join(repo, "evidence")
    os.makedirs(evidence_dir, exist_ok=True)
    evidence = {"generated_at": datetime.now(timezone.utc).isoformat(),
                "workdir": repo, "history": history, "verdict": verdict}
    json_path = os.path.join(evidence_dir, f"bench-{_stamp()}.json")
    with open(json_path, "w", encoding="utf-8") as fh:
        json.dump(evidence, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    md_path = json_path.replace(".json", ".md")
    with open(md_path, "w", encoding="utf-8") as fh:
        fh.write("# Bench MICELIO v3\n\n")
        fh.write(f"- Generaciones: {verdict['generations']}\n")
        fh.write(f"- Best inicial: {initial}\n- Best final: {final}\n")
        fh.write(f"- Mejora: {verdict['improvement']}\n")
        fh.write(f"- Generación máxima: {verdict['max_generation_reached']}\n")
        fh.write(f"- Linaje: {verdict['lineage']}\n\n")
        fh.write("| Generación | Best | Delta | Supervivientes | Castas | Coste (c) |\n")
        fh.write("|---|---|---|---|---|---|\n")
        for item in history:
            fh.write("| {generation} | {best_evaluation} | {delta} | {survivors} | "
                     "{role_diversity} | {cost} |\n".format(
                         generation=item["generation"], best_evaluation=item["best_evaluation"],
                         delta=item["delta"], survivors=item["survivors"],
                         role_diversity=item["role_diversity"],
                         cost=item["economy"]["cost_cents"]))
    _json_print({"verdict": verdict, "evidence_json": json_path, "evidence_md": md_path})
    return 0 if verdict["improved"] else 2


def cmd_status(args):
    engine = ColonyEngine(args.repo)
    _json_print(engine.status_summary())
    return 0


def cmd_lineage(args):
    engine = ColonyEngine(args.repo)
    payload = {"stats": engine.lineage.stats(), "tree": engine.lineage.public_tree(args.limit)}
    _json_print(payload)
    return 0


def cmd_economy(args):
    engine = ColonyEngine(args.repo)
    _json_print(engine.ledger.public_view(args.limit))
    return 0


def cmd_import_live(args):
    repo = prepare_repo(args.repo)
    engine = ColonyEngine(repo)
    result = engine.import_state(args.source)
    _json_print(result)
    return 0


def cmd_organism(args):
    """Ejecuta los órganos recuperados (sentidos, autocoder, construcción)."""
    from .autocoder import AutoCoder
    from .construction_manager import ConstructionManager
    from .mobile_senses import MobileSenses

    repo = os.path.abspath(args.repo)
    senses = MobileSenses(repo).scan()
    plan = AutoCoder(repo).plan()
    options = ConstructionManager(repo).generate_options()
    payload = {
        "senses": {"runtime": senses.get("runtime"),
                   "local_ai_available": senses.get("local_ai", {}).get("local_ai_available"),
                   "tools_detected": sum(1 for value in senses.get("tools", {}).values() if value)},
        "autocoder_tasks": len(plan.get("tasks", [])),
        "construction_options": len(options.get("options", [])),
    }
    _json_print(payload)
    return 0


def cmd_verify(args):
    engine = ColonyEngine(args.repo)
    state = engine.load_state()
    checks = []

    def check(name, ok, detail=""):
        checks.append({"name": name, "ok": bool(ok), "detail": detail})

    spores = state.get("virtual_spores", [])
    check("claves_de_estado", "colony_id" in state and "cycles" in state
          and "virtual_spores" in state and "safety_limits" in state)
    check("limite_esporas", len(spores) <= SAFE_LIMITS["max_virtual_spores"],
          f"{len(spores)} <= {SAFE_LIMITS['max_virtual_spores']}")
    survivors = state.get("selection", {}).get("survivors", [])
    check("limite_supervivientes", len(survivors) <= SAFE_LIMITS["max_survivors"])
    bounds_ok = True
    for spore in spores:
        strategy = spore.get("genome", {}).get("estrategia", {})
        temp = float(strategy.get("temperatura", 0.7) or 0.7)
        expl = float(strategy.get("exploracion", 0.3) or 0.3)
        mut = float(strategy.get("tasa_mutacion", 0.1) or 0.1)
        if not (SAFE_LIMITS["min_temperature"] <= temp <= SAFE_LIMITS["max_temperature"]):
            bounds_ok = False
        if not (SAFE_LIMITS["min_exploration"] <= expl <= SAFE_LIMITS["max_exploration"]):
            bounds_ok = False
        if not (0.01 <= mut <= 0.5):
            bounds_ok = False
    check("cotas_de_estrategia", bounds_ok)
    lineage_nodes = len([node for node in engine.lineage.data["nodes"].values()
                         if not node.get("placeholder")])
    check("linaje_registrado", lineage_nodes >= len(spores),
          f"nodos={lineage_nodes} esporas={len(spores)}")
    economy = engine.ledger.summary()["total"]
    check("economia_registrada", economy["records"] > 0,
          f"registros={economy['records']} coste={economy['cost_cents']}c")
    resources_ok = os.path.exists(os.path.join(args.repo, "memory", "resources.json"))
    check("recursos_inicializados", resources_ok)
    communication_ok = os.path.exists(os.path.join(args.repo, "memory", "communication.jsonl"))
    check("comunicacion_inicializada", communication_ok)
    if resources_ok:
        with open(os.path.join(args.repo, "memory", "resources.json"),
                  "r", encoding="utf-8") as fh:
            resources = json.load(fh)
        check("recursos_repartidos", len(resources.get("allocations", {})) > 0,
              f"asignaciones={len(resources.get('allocations', {}))}")
    ok = all(item["ok"] for item in checks)
    _json_print({"ok": ok, "checks": checks})
    return 0 if ok else 1


def build_parser():
    parser = argparse.ArgumentParser(prog="micelio", description="MICELIO v3")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="ejecutar ciclos evolutivos")
    run.add_argument("--repo", required=True)
    run.add_argument("--cycles", type=int, default=1)
    run.add_argument("--prefer-local-ai", action="store_true")
    run.set_defaults(func=cmd_run)

    bench = sub.add_parser("bench", help="experimento de evolución con evidencia")
    bench.add_argument("--workdir", required=True)
    bench.add_argument("--generations", type=int, default=8)
    bench.add_argument("--evidence-dir", default="")
    bench.set_defaults(func=cmd_bench)

    status = sub.add_parser("status", help="resumen del estado")
    status.add_argument("--repo", required=True)
    status.set_defaults(func=cmd_status)

    lineage = sub.add_parser("lineage", help="linajes registrados")
    lineage.add_argument("--repo", required=True)
    lineage.add_argument("--limit", type=int, default=40)
    lineage.set_defaults(func=cmd_lineage)

    economy = sub.add_parser("economy", help="contabilidad económica")
    economy.add_argument("--repo", required=True)
    economy.add_argument("--limit", type=int, default=40)
    economy.set_defaults(func=cmd_economy)

    imp = sub.add_parser("import-live", help="adoptar un estado de colonia existente")
    imp.add_argument("--repo", required=True)
    imp.add_argument("--source", required=True)
    imp.set_defaults(func=cmd_import_live)

    organism = sub.add_parser("organism", help="órganos recuperados (sentidos/autocoder/construcción)")
    organism.add_argument("--repo", required=True)
    organism.set_defaults(func=cmd_organism)

    verify = sub.add_parser("verify", help="invariantes del estado")
    verify.add_argument("--repo", required=True)
    verify.set_defaults(func=cmd_verify)
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
