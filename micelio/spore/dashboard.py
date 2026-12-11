"""Tablero vivo: se regenera durante el experimento y el navegador lo recarga solo."""

import html
import json
import os


def render(ruta, estado, eventos):
    filas = "".join("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
        html.escape(str(e.get("ciclo", ""))), html.escape(str(e.get("evento", ""))),
        html.escape(str(e.get("detalle", ""))), html.escape(str(e.get("ts", ""))))
        for e in eventos[-20:])
    contenido = """<!doctype html><html><head><meta charset="utf-8">
<meta http-equiv="refresh" content="2">
<title>MICELIO — espora aprendiz</title>
<style>body{font-family:monospace;background:#0d1117;color:#e6edf3;margin:24px}
h1{color:#58a6ff}.kpi{display:inline-block;border:1px solid #30363d;padding:12px 18px;margin:6px}
table{border-collapse:collapse;margin-top:16px}td,th{border:1px solid #30363d;padding:5px}
.b{color:#3fb950}.r{color:#f85149}</style></head><body>
<h1>MICELIO / OBSERVATORIO</h1>
<p>espora A: <b>%s</b> (%s) · espora B control: <b>%s</b> (%s)</p>
<div class="kpi">espiras activas<br><b>2</b></div>
<div class="kpi">actualizaciones A<br><b>%d</b></div>
<div class="kpi">actualizaciones B<br><b>%d</b></div>
<div class="kpi">acciones A<br><b>%d</b></div>
<div class="kpi">ciclo actual<br><b>%d</b></div>
<div class="kpi">mejora antes/después<br><b>%s</b></div>
<p>capacidad: %s</p>
<h3>Actividad reciente</h3>
<table><tr><th>ciclo</th><th>evento</th><th>detalle</th><th>hora</th></tr>%s</table>
<p>Datos vivos de la ejecución. Refresco automático cada 2 s.</p>
</body></html>""" % (
        html.escape(estado.get("espora_a", "")), html.escape(estado.get("modo_a", "")),
        html.escape(estado.get("espora_b", "")), html.escape(estado.get("modo_b", "")),
        int(estado.get("actualizaciones_a", 0)), int(estado.get("actualizaciones_b", 0)),
        int(estado.get("acciones_a", 0)), int(estado.get("ciclo", 0)),
        html.escape(str(estado.get("mejora", "pendiente"))),
        html.escape(str(estado.get("capacidad", ""))), filas)
    os.makedirs(os.path.dirname(ruta) or ".", exist_ok=True)
    with open(ruta + ".tmp", "w", encoding="utf-8") as fh:
        fh.write(contenido)
    os.replace(ruta + ".tmp", ruta)
