"""Observatorio del hábitat: cada indicador sale del estado real."""

import html
import json
import os
import shutil

_CSS = """
:root{--fondo:#0d1117;--panel:#161b22;--borde:#30363d;--texto:#e6edf3;--tenue:#8b949e;
--verde:#3fb950;--ambar:#d29922;--rojo:#f85149;--azul:#58a6ff}
*{box-sizing:border-box}body{margin:0;background:var(--fondo);color:var(--texto);
font:14px/1.5 ui-monospace,Consolas,monospace}header{padding:20px 28px;
border-bottom:1px solid var(--borde)}h1{font-size:20px;margin:0 0 4px}
h2{font-size:15px;color:var(--azul);margin:0 0 10px}
main{padding:20px 28px;display:grid;gap:18px}
section{background:var(--panel);border:1px solid var(--borde);border-radius:8px;padding:16px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px}
.kpi{border:1px solid var(--borde);border-radius:6px;padding:10px}
.kpi .v{font-size:20px;font-weight:700}.kpi .l{color:var(--tenue);font-size:12px}
table{width:100%;border-collapse:collapse;font-size:13px}
th,td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--borde);vertical-align:top}
th{color:var(--tenue)}.origen{color:var(--tenue);font-size:11px;word-break:break-all}
.ok{color:var(--verde)}.alerta{color:var(--ambar)}.mal{color:var(--rojo)}.sin{color:var(--tenue)}
"""


def _cuenta(valor):
    return valor if isinstance(valor, int) else len(valor or [])


def _e(valor):
    return html.escape(str(valor if valor is not None else "sin datos"))


def _tabla(cabeceras, filas, vacio="sin datos"):
    if not filas:
        return '<div class="sin">%s</div>' % vacio
    cabecera = "".join("<th>%s</th>" % _e(c) for c in cabeceras)
    cuerpo = "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % _e(c) for c in fila)
                     for fila in filas)
    return "<table><thead><tr>%s</tr></thead><tbody>%s</tbody></table>" % (cabecera, cuerpo)


def generar(estado, destino, aislamiento=None, extra=None):
    habitat = estado.get("habitat") or {}
    recursos = estado.get("recursos") or {}
    totales = estado.get("totales") or {}
    extra = extra or {}

    colonias = [(c.get("nombre"), ", ".join(c.get("especialidades") or []),
                 len(c.get("capacidades") or []), c.get("memoria"))
                for c in estado.get("colonias") or []]
    herramientas = [(h.get("nombre"), h.get("tipo"), h.get("version"),
                     (h.get("hash") or "")[:12], _cuenta(h.get("dependencias")),
                     _cuenta(h.get("pruebas")))
                    for h in estado.get("herramientas") or []]
    vistos = {}
    for e in estado.get("transferencias") or []:
        datos = e.get("datos") or {}
        colonia_origen = datos.get("origen") or datos.get("desde") or "sin datos"
        colonia_destino = datos.get("colonia") or datos.get("hacia") or "sin datos"
        clave = (datos.get("herramienta"), colonia_origen, colonia_destino)
        vistos[clave] = e.get("cuando")
    transferencias = [(h, o, d, c) for (h, o, d), c in vistos.items()]
    composiciones = [(h.get("nombre"), h.get("dependencias"))
                     for h in estado.get("herramientas") or []
                     if h.get("tipo") == "composicion"]
    eventos = [(e.get("cuando"), e.get("tipo")) for e in (estado.get("eventos") or [])[-20:]]

    bloque_aislamiento = ""
    if aislamiento:
        filas = [(k, "bloqueado" if not v.get("ok") else "permitido",
                  (v.get("error") or "")[:60]) for k, v in aislamiento.items()
                 if isinstance(v, dict)]
        bloque_aislamiento = """
<section><h2>6 · Sandbox (pruebas de aislamiento ejecutadas)</h2>
%s
<div class="origen">origen: micelio/habitat/sandbox.py · pruebas de red, subproceso,
escritura e import de os</div></section>""" % _tabla(
            ["prueba", "resultado", "detalle"], filas)

    documento = """<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>MICELIO · Hábitat</title><style>%s</style></head><body>
<header><h1>MICELIO · Hábitat %s</h1>
<div class="origen">%s · versión %s · runtime %s · sandbox %s</div></header>
<main>
<section><h2>1 · Identidad y recursos</h2>
<div class="grid">
<div class="kpi"><div class="v">%s</div><div class="l">colonias</div></div>
<div class="kpi"><div class="v">%s</div><div class="l">herramientas</div></div>
<div class="kpi"><div class="v">%s</div><div class="l">eventos</div></div>
<div class="kpi"><div class="v">%s</div><div class="l">ciclos</div></div>
<div class="kpi"><div class="v">%s</div><div class="l">CPUs</div></div>
<div class="kpi"><div class="v">%s</div><div class="l">red</div></div>
<div class="kpi"><div class="v">%s</div><div class="l">coste USD</div></div>
</div>
<div class="origen">origen: identidad.json + recursos.json + checkpoint.json</div></section>

<section><h2>2 · Colonias y especialización</h2>
%s
<div class="origen">origen: colonias/&lt;id&gt;/identidad.json + capacidades</div></section>

<section><h2>3 · Herramientas registradas</h2>
%s
<div class="origen">origen: herramientas/&lt;id&gt;.json (código, contrato, hash, pruebas)</div></section>

<section><h2>4 · Transferencias y composiciones</h2>
<h3>transferencias</h3>%s
<h3>composiciones</h3>%s
<div class="origen">origen: eventos.jsonl (tipo capacidad_instalada / composicion)</div></section>

<section><h2>5 · Últimos acontecimientos</h2>
%s
<div class="origen">origen: eventos.jsonl · append-only</div></section>
%s
%s
</main>
<footer>Observatorio generado desde el estado real del hábitat. Cada bloque indica su
archivo de origen. Los valores ausentes se muestran como «sin datos».</footer>
</body></html>""" % (
        _CSS, _e(habitat.get("nombre")), _e(habitat.get("creado")),
        _e(habitat.get("version")), _e(habitat.get("runtime")),
        _e(habitat.get("sandbox")),
        _e(totales.get("colonias")), _e(totales.get("herramientas")),
        _e(totales.get("eventos")), _e((estado.get("checkpoint") or {}).get("ciclo")),
        _e(recursos.get("cpu")), _e("sí" if recursos.get("red") else "no"),
        _e(recursos.get("coste_usd")),
        _tabla(["colonia", "especialidades", "capacidades", "lecciones"], colonias),
        _tabla(["herramienta", "tipo", "versión", "hash", "dependencias", "pruebas"],
               herramientas),
        _tabla(["herramienta", "desde", "hacia", "cuando"], transferencias),
        _tabla(["herramienta compuesta", "dependencias"], composiciones),
        _tabla(["cuando", "tipo"], eventos),
        bloque_aislamiento,
        _bloque_extra(extra))


    # Datos operativos de las colonias: misiones, comunicación y hábitat externo.
    bloque_cooperacion = _bloque_cooperacion(estado)
    bloque_operacion = _bloque_operacion(estado)
    documento = documento.replace(
        "</main>", bloque_cooperacion + bloque_operacion + "</main>"
    )

    os.makedirs(os.path.dirname(destino) or ".", exist_ok=True)
    with open(destino, "w", encoding="utf-8") as handle:
        handle.write(documento)
    return destino


def _bloque_extra(extra):
    if not extra:
        return ""
    filas = [(k, v) for k, v in extra.items()]
    return """
<section><h2>7 · Evidencia del experimento</h2>
%s
<div class="origen">origen: %s</div></section>""" % (
        _tabla(["condición", "valor"], filas),
        _e(extra.get("_origen") or "experimentos/habitat"))


def _bloque_cooperacion(estado):
    """Actividad de cooperación construida solo desde eventos persistidos."""
    eventos = [
        e for e in (estado.get("eventos") or [])
        if str(e.get("tipo") or "").startswith("cooperacion_")
    ]
    filas = []
    for evento in eventos[-40:]:
        datos = evento.get("datos") or {}
        seleccion = datos.get("seleccion") or {}
        elegido = seleccion.get("seleccionado") or {}
        informe = datos.get("informe") or {}
        cooperativo = informe.get("cooperativo") or {}
        baseline = informe.get("baseline") or {}
        retencion = informe.get("retencion") or {}
        proveedores = datos.get("proveedores") or [
            elegido.get("proveedor_a"), elegido.get("proveedor_b")
        ]
        por_semilla = informe.get("por_semilla") or []
        filas.append((
            evento.get("tipo"), datos.get("solicitud"),
            datos.get("solicitante") or datos.get("colonia"),
            ", ".join(str(x) for x in proveedores if x),
            datos.get("herramienta") or elegido.get("a"),
            (datos.get("hash") or "")[:12],
            "%s / %s" % (cooperativo.get("calidad", "—"),
                         baseline.get("calidad", "—")) if informe else "—",
            retencion.get("calidad", "—") if informe else "—",
            "%s casos / %s semillas" % (
                informe.get("n", "—"), len(por_semilla)
            ) if informe else "—",
            informe.get("interpretacion", "—"),
        ))
    if not filas:
        return ""
    return """
<section><h2>9 · Cooperación autónoma entre colonias</h2>
%s
<div class="origen">origen: eventos cooperacion_* y diario cooperacion/solicitudes.jsonl.
Calidad cooperativa / baseline y retención solo se muestran cuando existe evaluación.
Los registros representan decisiones y ejecuciones persistidas, no actividad simulada.</div>
</section>""" % _tabla(
        ["evento", "solicitud", "solicitante", "proveedores",
         "capacidad", "hash", "calidad coop./base", "retención",
         "muestra", "resultado"], filas
    )


def _bloque_operacion(estado):
    misiones = estado.get("misiones") or {}
    registros = misiones.get("registros") or []
    filas_misiones = [
        (m.get("id"), m.get("tipo"), m.get("colonia"),
         m.get("estado"), m.get("intentos"), m.get("creada"))
        for m in registros[-30:]
    ]
    comunicacion = estado.get("comunicacion") or {}
    buzones = comunicacion.get("buzones") or {}
    filas_buzones = [(nombre, pendientes) for nombre, pendientes in buzones.items()]
    mercado = estado.get("mercado") or {}
    esporas = mercado.get("esporas") or []
    filas_esporas = [
        (e.get("identidad"), e.get("colonia"), e.get("par"),
         e.get("ciclos"), e.get("actualizaciones_q"), e.get("entradas"),
         e.get("salidas"), e.get("ultima_recompensa"), e.get("errores"))
        for e in esporas
    ]
    eventos = estado.get("eventos") or []
    actividad = [
        (e.get("cuando"), e.get("tipo"),
         json.dumps(e.get("datos") or {}, ensure_ascii=False)[:180])
        for e in eventos[-30:]
    ]
    if not (misiones or comunicacion or mercado):
        return ""
    return """
<section><h2>8 · Operación de colonias y misiones</h2>
<div class="grid">
<div class="kpi"><div class="v">%s</div><div class="l">misiones registradas</div></div>
<div class="kpi"><div class="v">%s</div><div class="l">misiones pendientes</div></div>
<div class="kpi"><div class="v">%s</div><div class="l">publicaciones en tablero</div></div>
</div>
%s
<h3>Buzones persistentes</h3>%s
<h3>Esporas conectadas al mercado · %s</h3>%s
<h3>Actividad reciente</h3>%s
<div class="origen">origen: misiones.json, buzones de colonia, estado del adaptador y eventos.jsonl. Los valores son los observados al generar este informe.</div>
</section>""" % (
        _e(misiones.get("total", len(registros))),
        _e(misiones.get("pendientes", "sin datos")),
        _e(comunicacion.get("tablero_publicaciones", "sin datos")),
        _tabla(["misión", "tipo", "colonia", "estado", "intentos", "creada"], filas_misiones,
               "No hay misiones registradas"),
        _tabla(["colonia", "mensajes pendientes"], filas_buzones,
               "No hay buzones registrados"),
        _e(mercado.get("plataforma", "no conectado")),
        _tabla(["espora", "colonia", "par", "ciclos", "updates Q", "entradas",
                "salidas", "última recompensa", "errores"], filas_esporas,
               "Sin esporas de mercado en este estado"),
        _tabla(["cuando", "evento", "datos"], actividad, "Sin eventos recientes")
    )
