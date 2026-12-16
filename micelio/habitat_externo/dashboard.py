"""Dashboard del habitat externo, con mapa, curiosidad y refresco automatico."""

import html
import os


def render(ruta, estado, eventos):
    acciones = ", ".join("%s:%s" % (k, v) for k, v in estado.get("acciones", {}).items()) or "-"
    historial = estado.get("historial", [])
    curva = " → ".join("%.0f" % x for x in historial) or "-"
    progreso = estado.get("evaluacion_progreso") or {}
    episodio_activo = estado.get("episodio_en_curso") or {}
    if progreso:
        actividad = "evaluación %s/%s · semilla %s" % (
            progreso.get("actual"), progreso.get("total"), progreso.get("semilla"))
    elif episodio_activo:
        actividad = "episodio %s · paso %s · retorno parcial %s" % (
            episodio_activo.get("numero"), episodio_activo.get("pasos"),
            episodio_activo.get("retorno"))
    else:
        actividad = str(estado.get("conectado", "inicializando"))
    evaluacion = estado.get("evaluacion") or {}
    bloque_evaluacion = "sin evaluación completada"
    if evaluacion:
        bloque_evaluacion = (
            "política aprendida: %s · control aleatorio sin aprendizaje: %s · "
            "diferencia: %s · semillas reservadas: %s"
        ) % tuple(html.escape(str(evaluacion.get(clave, "—"))) for clave in (
            "retorno_aprendido", "retorno_control_aleatorio",
            "diferencia_vs_control", "semillas"))
    filas = "".join("<tr><td>%s</td><td>%s</td><td>%s</td></tr>" % (
        html.escape(str(e.get("episodio", ""))), html.escape(str(e.get("tipo", ""))),
        html.escape(str(e.get("detalle", "")))) for e in eventos[-12:])
    bloque_mapa = ""
    if estado.get("cobertura"):
        cob = estado["cobertura"]
        objetivos = "; ".join(str(o.get("objetivo")) for o in estado.get("objetivos", [])) or "-"
        hipotesis = "; ".join("%s/%s→%s" % (
            h.get("estado"), h.get("accion"), h.get("observado", {}).get("siguiente"))
            for h in estado.get("hipotesis", [])) or "-"
        bloque_mapa = """<h3>Mapa del hábitat</h3>
<p>estados conocidos: <b>%s</b> / %s (%.1f %%)</p>
<p>objetivos actuales: %s</p>
<p>últimas hipótesis: %s</p>
<p>descubrimientos registrados: %s</p>""" % (
            html.escape(str(cob.get("conocidos"))), html.escape(str(cob.get("posibles"))),
            100.0 * float(cob.get("fraccion", 0)), html.escape(objetivos),
            html.escape(hipotesis), html.escape(str(estado.get("descubrimientos", 0))))
    contenido = """<!doctype html><html><head><meta charset="utf-8">
<title>MICELIO — hábitat externo</title>
<meta http-equiv="refresh" content="3">
<style>body{font-family:monospace;background:#0d1117;color:#e6edf3;margin:24px}
.kpi{display:inline-block;border:1px solid #30363d;padding:10px 16px;margin:5px}
table{border-collapse:collapse}td,th{border:1px solid #30363d;padding:4px}
h1{color:#58a6ff}.v{color:#3fb950}</style></head><body>
<h1>MICELIO / HABITAT EXTERNO</h1>
<p role="status" aria-live="polite" aria-atomic="true">estado: <b>%s</b> · habitat: <b>%s</b> · espora: <b>%s</b></p>
<p>actividad actual: <b>%s</b></p>
<p><button type="button" onclick="location.reload()">Actualizar datos ahora</button></p>
<p>mision: %s</p>
<div class="kpi">episodios<br><b>%s</b></div>
<div class="kpi">pasos<br><b>%s</b></div>
<div class="kpi">retorno ultimo<br><b>%s</b></div>
<div class="kpi">mejor retorno<br><b>%s</b></div>
<div class="kpi">estados Q<br><b>%s</b></div>
<div class="kpi">errores<br><b>%s</b></div>
<p>acciones: %s</p>
<p>retornos por episodio (últimos): %s</p>
<p>evaluación reservada: %s</p>
%s
<h3>Actividad reciente</h3>
<table><tr><th>episodio</th><th>evento</th><th>detalle</th></tr>%s</table>
<p>Simulación local de CartPole/Gymnasium. El panel vuelve a leer el último checkpoint cada tres segundos.</p>
</body></html>""" % (
        html.escape(str(estado.get("conectado"))), html.escape(str(estado.get("habitat"))),
        html.escape(str(estado.get("identidad"))), html.escape(actividad), html.escape(str(estado.get("mision"))),
        html.escape(str(estado.get("episodios"))), html.escape(str(estado.get("pasos"))),
        html.escape(str(estado.get("retorno"))), html.escape(str(estado.get("mejor"))),
        html.escape(str(estado.get("estados_q"))), html.escape(str(estado.get("errores"))),
        html.escape(acciones), html.escape(curva), bloque_evaluacion, bloque_mapa, filas)
    os.makedirs(os.path.dirname(ruta) or ".", exist_ok=True)
    with open(ruta + ".tmp", "w", encoding="utf-8") as fh:
        fh.write(contenido)
    os.replace(ruta + ".tmp", ruta)
