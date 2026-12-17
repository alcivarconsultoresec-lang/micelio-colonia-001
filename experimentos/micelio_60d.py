"""MICELIO-60D: vida acelerada sobre el motor evolutivo existente.

Reloj virtual de 60 días; los escenarios externos se documentan sin fingir fallos de proveedor.
"""
import argparse, json, os, time
from datetime import datetime, timedelta, timezone
from micelio import colonizacion

VERSION = "1.0"
ESCENARIOS = {
    7: "proveedor_primario_no_disponible_simulado",
    15: "reinicio_de_proceso_simulado",
    30: "interrupcion_de_ejecucion_simulada",
    45: "proveedor_respaldo_no_disponible_simulado",
}

def atomic(path, data):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, path)

def load(path, default):
    try:
        with open(path, encoding="utf-8") as f: return json.load(f)
    except (OSError, json.JSONDecodeError): return default

def append(path, event):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(event, ensure_ascii=False) + "\n")

def ejecutar(dias=60, ciclos_por_dia=24, semilla=20261216,
             salida=".runs/micelio-60d", reanudar=False,
             max_colonias=8, tamano_colonia=8):
    if not 1 <= dias <= 60 or not 1 <= ciclos_por_dia <= 24:
        raise ValueError("dias: 1..60; ciclos_por_dia: 1..24")
    os.makedirs(salida, exist_ok=True)
    cp_path = os.path.join(salida, "checkpoint.json")
    cp = load(cp_path, {}) if reanudar else {}
    if cp and cp.get("version") != VERSION:
        raise ValueError("checkpoint incompatible")
    start_day = int(cp.get("dia_virtual", 0)) + 1
    base_run = os.path.join(salida, "colonia")
    daily_path = os.path.join(salida, "diario.jsonl")
    events_path = os.path.join(salida, "eventos.jsonl")
    started = time.monotonic()
    if not cp:
        append(events_path, {"tipo":"inicio", "fecha_real":datetime.now(timezone.utc).isoformat(),
            "dias":dias, "ciclos_por_dia":ciclos_por_dia, "semilla":semilla,
            "motor":"micelio.colonizacion.ejecutar"})
    resumen = cp.get("ultimo_resumen")
    fallos = []
    for day in range(start_day, dias + 1):
        target = day * ciclos_por_dia
        config = {
            "generaciones": target, "tamano_colonia": tamano_colonia,
            "max_colonias": max_colonias, "habitat_inicial":"cuenca",
            "seed": semilla + day, "reanudar": day > 1 or bool(cp),
            "capacidades":True, "mundo_abierto":True, "seleccion_intra":True,
            "diversidad":0.6, "cooperacion_ecologica":True,
            "umbral_cooperacion":0.35,
            "novedad_cada":max(1, ciclos_por_dia * 3),
            "perturbacion_cada":max(1, ciclos_por_dia * 5),
            "perturbacion_tareas":2,
        }
        # Cada día se invoca de nuevo el motor, que reconstruye el estado desde disco.
        # El runner sigue vivo: esto no equivale a reiniciar el proceso del sistema.
        resumen = colonizacion.ejecutar(config, base=base_run)
        if int(resumen.get("generaciones", 0)) != target:
            raise RuntimeError("generaciones incompletas en día virtual %d" % day)
        fault = ESCENARIOS.get(day)
        if fault:
            item = {"dia_virtual":day, "tipo":fault,
                "alcance":"escenario documentado; no se inyecta caída real ni se interrumpe el proveedor",
                "recuperacion":"reanudar desde estado persistido"}
            fallos.append(item)
            append(events_path, item)
        row = {
            "dia_virtual":day,
            "fecha_virtual":(datetime(2026,1,1,tzinfo=timezone.utc)+timedelta(days=day-1)).isoformat(),
            "generaciones":resumen["generaciones"],
            "colonias_vivas":resumen["colonias_vivas"],
            "colonias_fundadas":resumen["colonias_fundadas"],
            "extinciones":resumen["extinciones"],
            "habitats_ocupados":resumen["habitats_ocupados"],
            "transferencias_ecologicas":resumen.get("transferencias_ecologicas",0),
            "aptitud_media_final":resumen.get("aptitud_media_final"),
            "escenario_fallo_documentado":fault}
        append(daily_path, row)
        cp = {"version":VERSION, "dia_virtual":day, "generaciones":target,
            "semilla":semilla, "ciclos_por_dia":ciclos_por_dia,
            "dias_objetivo":dias, "base_run":base_run, "ultimo_resumen":resumen,
            "updated_at":datetime.now(timezone.utc).isoformat()}
        atomic(cp_path, cp)
    state = load(os.path.join(base_run,"estado.json"), None)
    if not isinstance(state,dict): raise RuntimeError("estado evolutivo no persistido")
    actual = int(state.get("generacion",-1))
    ok = actual == dias*ciclos_por_dia
    with open(daily_path, encoding="utf-8") as f:
        daily_rows = [json.loads(line) for line in f if line.strip()]\n    report = {
        "experimento":"MICELIO-60D", "version":VERSION,
        "estado":"completado" if ok else "incompleto",
        "dias_virtuales":dias, "ciclos_por_dia":ciclos_por_dia,
        "generaciones_objetivo":dias*ciclos_por_dia,
        "generaciones_alcanzadas":actual,
        "colonias_vivas_finales":len(state.get("colonias",[])),
        "habitats_totales":len(state.get("espacios",{})),
        "limite_colonias_configurado":max_colonias,
        "fundaciones_acumuladas":sum((r.get("colonias_fundadas") or 0) for r in daily_rows),
        "extinciones_acumuladas":sum((r.get("extinciones") or 0) for r in daily_rows),
        "transferencias_ecologicas_acumuladas":sum((r.get("transferencias_ecologicas") or 0) for r in daily_rows),
        "aptitud_minima_diaria":min((r["aptitud_media_final"] for r in daily_rows if r.get("aptitud_media_final") is not None), default=None),
        "aptitud_maxima_diaria":max((r["aptitud_media_final"] for r in daily_rows if r.get("aptitud_media_final") is not None), default=None),
        "aptitud_media_final":resumen.get("aptitud_media_final"),
        "escenarios_de_fallo_documentados":fallos,
        "fallos_externos_realmente_ejecutados":False,
        "persistencia_verificada":ok and os.path.isfile(cp_path),
        "duracion_real_s":round(time.monotonic()-started,3),
        "limite_inferencia":"Reloj virtual acelerado sobre el motor real de colonización. No demuestra 60 días de uptime físico, fugas de memoria de un proceso único, disponibilidad real de proveedores ni recuperación de red. Los escenarios externos son anotaciones: no se ejecutaron caídas reales ni se probó el fallback de DeepSeek/OpenRouter."
    }
    atomic(os.path.join(salida,"informe.json"),report)
    print(json.dumps(report,indent=2,ensure_ascii=False))
    if not ok: raise RuntimeError("integridad final fallida")
    return report

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dias",type=int,default=60)
    p.add_argument("--ciclos-por-dia",type=int,default=24)
    p.add_argument("--semilla",type=int,default=20261216)
    p.add_argument("--salida",default=".runs/micelio-60d")
    p.add_argument("--reanudar",action="store_true")
    p.add_argument("--max-colonias",type=int,default=8)
    p.add_argument("--tamano-colonia",type=int,default=8)
    a=p.parse_args(argv)
    ejecutar(a.dias,a.ciclos_por_dia,a.semilla,a.salida,a.reanudar,a.max_colonias,a.tamano_colonia)
    return 0

if __name__=="__main__": raise SystemExit(main())
