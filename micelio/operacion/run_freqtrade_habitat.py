"""Runtime local: MICELIO decide, Freqtrade ejecuta dry-run y contabiliza."""
from __future__ import annotations

import html
import json
import os
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from micelio.habitat.freqtrade import HabitatFreqtrade

ROOT = Path(os.getenv("MICELIO_HABITAT_DIR", "/app/.runs/habitat-freqtrade"))
DASH = Path(os.getenv("MICELIO_DASHBOARD_DIR", "/app/dashboard"))
INTERVAL = max(3.0, float(os.getenv("MICELIO_CYCLE_SECONDS", "5")))
STATE = {"updated": None, "error": None, "organism": None}


def money(value):
    try:
        return f"${float(value):,.2f}"
    except (TypeError, ValueError):
        return "—"


def render(data):
    market = data.get("mercado", {})
    conn = market.get("conexion") or {}
    balance = conn.get("balance") or {}
    profit = conn.get("rendimiento") or {}
    spores = market.get("esporas") or []
    positions = conn.get("posiciones") or []
    missions = data.get("misiones") or {}
    mission_records = missions.get("registros") or []
    capabilities = data.get("capacidades") or {}
    capability_rows = "".join(
        "<tr><td>{}</td><td>{}</td><td>{}</td><td><code>{}</code></td></tr>".format(
            html.escape(str(colonia)),
            html.escape(str(cap.get("nombre") or cap.get("id") or "")),
            html.escape(str(cap.get("tipo") or "")),
            html.escape(str(cap.get("hash") or "")[:16]),
        )
        for colonia, items in capabilities.items()
        for cap in items
    ) or "<tr><td colspan='4'>Las colonias todavía no han adquirido capacidades</td></tr>"
    mission_rows = "".join(
        "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
            html.escape(str(m.get("id", ""))),
            html.escape(str(m.get("tipo", ""))),
            html.escape(str(m.get("colonia", ""))),
            html.escape(str(m.get("estado", ""))),
            m.get("intentos", 0),
        ) for m in mission_records[-12:]
    ) or "<tr><td colspan='5'>Todavía no hay misiones</td></tr>"
    def val(obj, *keys):
        for key in keys:
            if isinstance(obj, dict) and obj.get(key) is not None:
                return obj[key]
        return None
    total_profit = val(profit, "profit_all_coin", "profit_closed_coin", "profit_all")
    rows = "".join(
        "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
            html.escape(str(s.get("identidad",""))),
            html.escape(str(s.get("par",""))),
            html.escape(str(s.get("ultima_accion","—"))),
            s.get("ciclos",0), s.get("actualizaciones_q",0),
            money(s.get("ultima_recompensa")), s.get("errores",0))
        for s in spores
    )
    pos_rows = "".join(
        "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
            html.escape(str(p.get("pair",""))),
            html.escape(str(p.get("open_rate","—"))),
            html.escape(str(p.get("current_rate","—"))),
            money(p.get("profit_abs")))
        for p in positions if isinstance(p,dict)
    ) or "<tr><td colspan='4'>No hay operaciones abiertas</td></tr>"
    status = "CONECTADO · SIMULACIÓN" if conn.get("conectado") and conn.get("dry_run") else "SIN CONEXIÓN / REVISAR"
    return f"""<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="refresh" content="5"><title>MICELIO · Trading</title>
<style>body{{font:16px system-ui;background:#101820;color:#edf3f5;margin:0;padding:24px}}main{{max-width:1100px;margin:auto}}h1{{font-size:30px}}.status{{padding:14px;background:#173b32;border-radius:10px}}.cards{{display:flex;gap:12px;flex-wrap:wrap;margin:18px 0}}.card{{background:#1c2b36;padding:16px;border-radius:10px;min-width:180px;flex:1}}.n{{font-size:25px;font-weight:700}}table{{width:100%;border-collapse:collapse;background:#1c2b36;margin:12px 0 24px}}td,th{{padding:12px;border-bottom:1px solid #354650;text-align:left}}small{{color:#9fb2bd}}.warning{{color:#ffcf70}}</style><main>
<h1>MICELIO · Operación de trading</h1><div class="status">{status} · Actualizado {html.escape(str(STATE.get("updated") or "—"))}</div>
<div class="cards"><div class="card"><small>Capital simulado</small><div class="n">{money(val(balance,"total","total_balance"))}</div></div>
<div class="card"><small>Ganancia / pérdida reportada por Freqtrade</small><div class="n">{money(total_profit)}</div></div>
<div class="card"><small>Posiciones abiertas</small><div class="n">{len(positions) if isinstance(positions,list) else 0}</div></div>
<div class="card"><small>Colonias de mercado</small><div class="n">{len(spores)}</div></div>
<div class="card"><small>Misiones pendientes</small><div class="n">{missions.get("pendientes", 0)}</div></div></div>
<h2>Esporas</h2><table><tr><th>Espora</th><th>Par</th><th>Última decisión</th><th>Ciclos</th><th>Aprendizajes Q</th><th>Última recompensa</th><th>Errores</th></tr>{rows or "<tr><td colspan='7'>Esperando datos</td></tr>"}</table>
<h2>Capacidades adquiridas y compuestas</h2><table><tr><th>Colonia</th><th>Herramienta</th><th>Tipo</th><th>Hash</th></tr>{capability_rows}</table>
<h2>Misiones y capacidades</h2><table><tr><th>ID</th><th>Misión</th><th>Colonia</th><th>Estado</th><th>Intentos</th></tr>{mission_rows}</table>
<h2>Operaciones abiertas</h2><table><tr><th>Par</th><th>Entrada</th><th>Precio actual</th><th>P&amp;L flotante</th></tr>{pos_rows}</table>
<p><small>Las órdenes y el P&amp;L provienen del motor Freqtrade. Cuenta dry-run: no hay dinero real en riesgo. Rentabilidad no demostrada.</small></p>
{f"<p class='warning'>Aviso runtime: {html.escape(str(STATE['error']))}</p>" if STATE.get("error") else ""}
</main></html>"""


def preparar_misiones_iniciales(org):
    """Siembra dos misiones de capacidad una sola vez en un hábitat nuevo."""
    estado = org.estado(consultar_plataforma=False)
    misiones = estado.get("misiones") or {}
    if int(misiones.get("total", 0)) == 0:
        org.encolar_mision("programar_extraccion", espora="alfa")
        org.encolar_mision("programar_clasificacion", espora="beta")
        org.encolar_mision("cooperar_capacidades", espora="alfa",
                           parametros={"origen": "alfa", "destino": "beta"})


def ejecutar_ciclo_operativo(org):
    """Avanza mercado y procesa como máximo una misión persistente por ciclo."""
    resultados_mercado = org.ciclo()
    resultados_misiones = org.procesar_misiones(limite=1)
    return resultados_mercado, resultados_misiones


def refresh(org):
    while True:
        try:
            results, mission_results = ejecutar_ciclo_operativo(org)
            data = org.estado(consultar_plataforma=True)
            STATE.update(updated=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
                         error=None, organism=data)
            DASH.mkdir(parents=True, exist_ok=True)
            (DASH / "index.html").write_text(render(data), encoding="utf-8")
            (DASH / "estado.json").write_text(json.dumps(
                {"updated": STATE["updated"], "cycle_results": results,
                 "mission_results": mission_results, "state": data},
                ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception as exc:
            STATE["error"] = f"{type(exc).__name__}: {exc}"
            DASH.mkdir(parents=True, exist_ok=True)
            (DASH / "index.html").write_text(
                "<h1>MICELIO: esperando conexión con Freqtrade</h1><pre>" +
                html.escape(STATE["error"]) + "</pre>", encoding="utf-8")
        time.sleep(INTERVAL)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = DASH / ("estado.json" if self.path.startswith("/estado.json") else "index.html")
        try:
            payload = path.read_bytes()
        except OSError:
            payload = b"MICELIO iniciando"
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8" if path.suffix == ".json" else "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)
    def log_message(self, *_):
        pass


def main():
    org = HabitatFreqtrade(str(ROOT), stake=float(os.getenv("MICELIO_STAKE_USDT","50")))
    preparar_misiones_iniciales(org)
    threading.Thread(target=refresh, args=(org,), daemon=True).start()
    print("MICELIO dashboard: http://127.0.0.1:8899", flush=True)
    ThreadingHTTPServer(("0.0.0.0", 8899), Handler).serve_forever()


if __name__ == "__main__":
    main()
