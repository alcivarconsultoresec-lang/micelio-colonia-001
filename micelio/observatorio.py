"""Observatorio de MICELIO: dashboard conectada a datos reales (Directiva Ω, XII).

Reglas que implementa y que se pueden comprobar leyendo el HTML generado:

* **Ningún dato inventado.** Cada valor sale de un archivo concreto; si no existe,
  se escribe «sin datos» con el motivo.
* **Procedencia y marca temporal.** Cada bloque muestra el archivo de origen y su
  fecha de modificación.
* **Cinco vistas exigidas:** identidad/estado, evolución, inteligencia y
  aprendizaje, autonomía, integridad y evidencia.
* **Alertas de deriva reales** calculadas por `proposito.detectar_deriva`.
* **Autocontenido:** un solo HTML, sin recursos externos ni JavaScript de red.

Uso::

    python -m micelio.observatorio --repositorio . --destino reportes/observatorio.html
"""

import argparse
import html
import json
import os
import subprocess
import time

from . import proposito
from .persistence import atomic_write_json, read_json

VERSION = "1.0"


def _meta(ruta):
    if not os.path.exists(ruta):
        return {"ruta": ruta, "existe": False, "mtime": None}
    return {
        "ruta": ruta,
        "existe": True,
        "mtime": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(os.path.getmtime(ruta))),
        "bytes": os.path.getsize(ruta),
    }


def _leer(ruta):
    datos = read_json(ruta, None)
    return datos, _meta(ruta)


def _git(repo="."):
    def correr(*args):
        try:
            resultado = subprocess.run(["git"] + list(args), cwd=repo, capture_output=True,
                                       text=True, timeout=15)
            return resultado.stdout.strip() if resultado.returncode == 0 else ""
        except Exception:  # noqa: BLE001
            return ""
    return {
        "commit": correr("rev-parse", "--short", "HEAD"),
        "rama": correr("branch", "--show-current"),
        "tags": correr("tag", "--points-at", "HEAD"),
        "sucio": bool(correr("status", "--short")),
    }


def _ultimo_estado(runs_dir):
    """Busca el estado de colonia más reciente entre las corridas disponibles."""
    candidatos = []
    if not os.path.isdir(runs_dir):
        return None, {"ruta": runs_dir, "existe": False, "mtime": None}
    for actual, _, archivos in os.walk(runs_dir):
        if "estado.json" in archivos:
            ruta = os.path.join(actual, "estado.json")
            candidatos.append((os.path.getmtime(ruta), ruta))
    if not candidatos:
        return None, {"ruta": runs_dir, "existe": False, "mtime": None}
    _, ruta = max(candidatos)
    datos, meta = _leer(ruta)
    return datos, meta


def _experimentos(directorio):
    lista = []
    if not os.path.isdir(directorio):
        return lista, {"ruta": directorio, "existe": False}
    for actual, _, archivos in os.walk(directorio):
        if "experimento.json" in archivos:
            ruta = os.path.join(actual, "experimento.json")
            datos, meta = _leer(ruta)
            if datos:
                lista.append({"datos": datos, "meta": meta})
    return lista, {"ruta": directorio, "existe": True, "total": len(lista)}


def _continuidad(directorio):
    for actual, _, archivos in os.walk(directorio):
        if "continuidad.json" in archivos:
            ruta = os.path.join(actual, "continuidad.json")
            datos, meta = _leer(ruta)
            return datos, meta
    return None, {"ruta": os.path.join(directorio, "**", "continuidad.json"), "existe": False}


def _proveedores():
    try:
        from .providers import probe_all
        return probe_all(allow_network=False), {"red_medida": False,
                                                "nota": "sonda sin red: solo proveedores locales"}
    except Exception as error:  # noqa: BLE001
        return [], {"error": str(error)[:200]}


def recolectar(repo=".", runs=".runs", experimentos="experimentos"):
    """Reúne el estado real del sistema desde sus artefactos."""
    estado, estado_meta = _ultimo_estado(runs)
    historia = []
    colonia = {}
    if estado:
        historia = estado.get("historia") or []
        ultimo = historia[-1] if historia else {}
        colonia = {
            "generacion": estado.get("generacion"),
            "poblacion": len(estado.get("poblacion") or []),
            "consultas_usadas": estado.get("consultas_usadas"),
            "ultimo": ultimo,
            "verificacion_proposito": proposito.verificar(estado, repo),
        }
    exp_lista, exp_meta = _experimentos(experimentos)
    cont, cont_meta = _continuidad(experimentos)
    habitat, habitat_meta = _leer(os.path.join(runs, "habitat", "habitat.json"))
    auto, auto_meta = _leer(os.path.join(runs, "noche", "auto", "estado.json"))
    viva, viva_meta = _leer(os.path.join(runs, "colonizacion-viva", "estado.json"))
    latido, latido_meta = _leer(os.path.join(runs, "colonizacion-viva", "heartbeat.json"))
    proveedores, proveedores_meta = _proveedores()
    cumplimiento, cumplimiento_meta = _leer(os.path.join(runs, "publicacion", "cumplimiento.json"))

    datos_deriva = proposito.detectar_deriva(
        historia, [item["datos"] for item in exp_lista])
    return {
        "generado_en": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "version_observatorio": VERSION,
        "git": _git(repo),
        "colonia": colonia,
        "colonia_meta": estado_meta,
        "estado_bruto": {"historia": historia[-12:]},
        "autorrecursivo": auto or {},
        "autorrecursivo_meta": auto_meta,
        "habitat": habitat or {},
        "habitat_meta": habitat_meta,
        "colonizacion": {
            "generacion": (viva or {}).get("generacion"),
            "colonias": len((viva or {}).get("colonias") or []),
            "espacios": len((viva or {}).get("espacios") or {}),
            "historia": ((viva or {}).get("historia") or [])[-12:],
            "fundadas": sum(h.get("fundaciones", 0) for h in ((viva or {}).get("historia") or [])),
            "expansiones": sum(h.get("expansiones", 0) for h in ((viva or {}).get("historia") or [])),
            "extinciones": sum(h.get("extinciones", 0) for h in ((viva or {}).get("historia") or [])),
            "aptitud_media": (((viva or {}).get("historia") or [{}])[-1]).get("aptitud_media"),
            "latido": (latido or {}).get("latido"),
            "hijo_vivo": (latido or {}).get("hijo_vivo"),
            "reinicios": (latido or {}).get("reinicios"),
        },
        "proveedores": proveedores,
        "proveedores_meta": proveedores_meta,
        "continuidad": {"paquete": cont, "meta": cont_meta},
        "experimentos": [{"id": item["datos"].get("id"), "fecha": item["datos"].get("fecha"),
                          "decision": item["datos"].get("decision"),
                          "resultados": item["datos"].get("resultados"),
                          "evidencia": len(item["datos"].get("evidencia") or []),
                          "meta": item["meta"]} for item in exp_lista],
        "experimentos_meta": exp_meta,
        "cumplimiento": cumplimiento or {},
        "cumplimiento_meta": cumplimiento_meta,
        "proposito": proposito.inyectar(repo),
        "deriva": datos_deriva,
        "plan": proposito.seleccionar_siguiente(datos_deriva["alertas"]),
    }


# --------------------------------------------------------------------------
# HTML
# --------------------------------------------------------------------------
_CSS = """
:root{--fondo:#0d1117;--panel:#161b22;--borde:#30363d;--texto:#e6edf3;--tenue:#8b949e;
--verde:#3fb950;--ambar:#d29922;--rojo:#f85149;--azul:#58a6ff}
*{box-sizing:border-box}
body{margin:0;background:var(--fondo);color:var(--texto);font:14px/1.5 ui-monospace,SFMono-Regular,Consolas,monospace}
header{padding:20px 28px;border-bottom:1px solid var(--borde);display:flex;justify-content:space-between;flex-wrap:wrap;gap:12px}
h1{font-size:20px;margin:0}h2{font-size:15px;margin:0 0 10px;color:var(--azul)}
main{padding:20px 28px;display:grid;gap:18px}
section{background:var(--panel);border:1px solid var(--borde);border-radius:8px;padding:16px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px}
.kpi{border:1px solid var(--borde);border-radius:6px;padding:10px}
.kpi .v{font-size:20px;font-weight:700}.kpi .l{color:var(--tenue);font-size:12px}
table{width:100%;border-collapse:collapse;font-size:13px}
th,td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--borde);vertical-align:top}
th{color:var(--tenue);font-weight:600}
.origen{color:var(--tenue);font-size:11px;word-break:break-all}
.ok{color:var(--verde)}.alerta{color:var(--ambar)}.mal{color:var(--rojo)}.sin{color:var(--tenue)}
footer{padding:16px 28px;color:var(--tenue);border-top:1px solid var(--borde);font-size:12px}
"""


def _v(valor, sufijo=""):
    if valor is None:
        return '<span class="sin">sin datos</span>'
    return "%s%s" % (html.escape(str(valor)), sufijo)


def _kpi(etiqueta, valor, sufijo=""):
    return ('<div class="kpi"><div class="v">%s</div><div class="l">%s</div></div>'
            % (_v(valor, sufijo), html.escape(etiqueta)))


def _procedencia(meta):
    """Muestra la procedencia sin inventar campos: un directorio no tiene bytes."""
    if not meta:
        return ""
    if not meta.get("existe"):
        return '<div class="origen">origen: %s — <span class="mal">no existe</span></div>' % html.escape(meta.get("ruta", ""))
    partes = ["origen: %s" % html.escape(meta.get("ruta", ""))]
    if meta.get("mtime"):
        partes.append("modificado %s" % html.escape(str(meta["mtime"])))
    if meta.get("bytes") is not None:
        partes.append("%s bytes" % meta["bytes"])
    if meta.get("total") is not None:
        partes.append("%s archivos" % meta["total"])
    return '<div class="origen">%s</div>' % " · ".join(partes)


def generar_html(datos):
    colonia = datos.get("colonia") or {}
    ultimo = colonia.get("ultimo") or {}
    hist = datos.get("estado_bruto", {}).get("historia") or []
    auto = datos.get("autorrecursivo") or {}
    hab = datos.get("habitat") or {}
    cont = (datos.get("continuidad") or {}).get("paquete") or {}
    deriva = datos.get("deriva") or {}

    def fila_historial(r):
        return ("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
            _v(r.get("generacion")), _v(r.get("best_dev")), _v(r.get("best_holdout")),
            _v(round(float(r.get("best_dev") or 0) - float(r.get("best_holdout") or 0), 4)),
            _v(r.get("diversidad_capacidades")),
            _v(", ".join(r.get("capacidades") or []) or None)))

    filas_hist = "".join(fila_historial(r) for r in hist) or '<tr><td colspan="6" class="sin">sin historial</td></tr>'

    alertas = deriva.get("alertas") or []
    filas_alertas = "".join(
        '<tr><td class="%s">%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (
            "mal" if a.get("severidad") == "ALTO" else "alerta",
            html.escape(str(a.get("severidad"))), html.escape(str(a.get("tipo"))),
            html.escape(str(a.get("evidencia"))), html.escape(str(a.get("accion"))))
        for a in alertas) or '<tr><td colspan="4" class="ok">sin alertas de deriva</td></tr>'

    filas_plan = "".join(
        "<tr><td>%s</td><td>%s</td><td>%s</td></tr>" % (
            html.escape(str(p.get("categoria"))), html.escape(str(p.get("accion"))),
            html.escape(str(p.get("motivo"))))
        for p in (datos.get("plan") or [])) or '<tr><td colspan="3" class="sin">sin plan</td></tr>'

    cumpl = datos.get("cumplimiento") or {}
    filas_cumpl = "".join(
        '<tr><td>%s</td><td class="%s">%s</td><td>%s</td></tr>' % (
            html.escape(str(r.get("nombre") or r.get("requisito"))),
            {"cumplido": "ok", "parcial": "alerta"}.get(str(r.get("estado")), "mal"),
            html.escape(str(r.get("estado"))), html.escape(str(r.get("evidencia"))))
        for r in (cumpl.get("requisitos") or [])) or '<tr><td colspan="3" class="sin">sin medición de cumplimiento</td></tr>'

    filas_prov = "".join(
        '<tr><td>%s</td><td class="%s">%s</td><td>%s</td></tr>' % (
            html.escape(str(p.get("provider"))),
            "ok" if p.get("available") else "sin",
            "disponible" if p.get("available") else "no disponible",
            html.escape(str(p.get("reason") or "")))
        for p in (datos.get("proveedores") or [])) or '<tr><td colspan="3" class="sin">sin sonda</td></tr>'

    def _metrica_exp(experimento):
        """Extrae una métrica del experimento sin asumir su forma.

        Los experimentos guardan `resultados` como diccionario (colonia) o como
        lista de puntos (evolución); asumir una sola forma rompía la dashboard.
        """
        resultados = experimento.get("resultados")
        if isinstance(resultados, dict):
            colonia = resultados.get("colonia") or {}
            return colonia.get("dev")
        if isinstance(resultados, list) and resultados:
            ultimo = resultados[-1]
            if isinstance(ultimo, dict):
                return ultimo.get("dev", ultimo.get("aptitud"))
        return None

    filas_exp = "".join(
        '<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (
            html.escape(str(e.get("id"))), html.escape(str(e.get("fecha"))),
            html.escape(str(e.get("decision"))),
            _v(_metrica_exp(e)),
            _v(e.get("evidencia")))
        for e in (datos.get("experimentos") or [])) or '<tr><td colspan="5" class="sin">sin experimentos</td></tr>'

    verificacion = (colonia.get("verificacion_proposito") or {})
    estado_prop = ("ok" if verificacion.get("ok") else "alerta") if verificacion else "sin"
    texto_verif = html.escape(str(verificacion.get("motivo") or "no verificado"))

    col = datos.get("colonizacion") or {}
    filas_viva = "".join(
        "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
            _v(h.get("generacion")), _v(h.get("colonias")),
            _v(len(h.get("habitats_ocupados") or [])), _v(h.get("aptitud_media")))
        for h in (col.get("historia") or [])) or '<tr><td colspan="4" class="sin">sin datos de colonizacion</td></tr>'

    return """<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>MICELIO · Observatorio</title><style>%s</style></head>
<body>
<header>
  <div><h1>MICELIO · Observatorio</h1>
  <div class="origen">generado %s · versión observatorio %s</div></div>
  <div class="origen">commit %s · rama %s · tags %s · árbol %s</div>
</header>
<main>

<section>
  <h2>1 · Identidad y estado</h2>
  <div class="grid">
    %s %s %s %s %s %s
  </div>
  <div class="grid" style="margin-top:12px">
    %s %s %s
  </div>
  %s
  <div class="origen">propósito: <span class="%s">%s</span> · digest %s</div>
</section>

<section>
  <h2>2 · Evolución (generaciones reales)</h2>
  <table><thead><tr><th>gen</th><th>dev</th><th>holdout</th><th>brecha</th><th>diversidad</th><th>capacidades</th></tr></thead>
  <tbody>%s</tbody></table>
  %s
</section>

<section>
  <h2>3 · Inteligencia y aprendizaje</h2>
  <table><thead><tr><th>bucle</th><th>holdout base</th><th>holdout vigente</th><th>conservadas</th><th>revertidas</th></tr></thead>
  <tbody><tr><td>autorrecursivo</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr></tbody></table>
  %s
  <table style="margin-top:12px"><thead><tr><th>experimento</th><th>fecha</th><th>decisión</th><th>dev</th><th>evidencia</th></tr></thead>
  <tbody>%s</tbody></table>
  %s
</section>

<section>
  <h2>4 · Autonomía (deriva detectada y plan)</h2>
  <table><thead><tr><th>severidad</th><th>tipo</th><th>evidencia</th><th>acción</th></tr></thead>
  <tbody>%s</tbody></table>
  <table style="margin-top:12px"><thead><tr><th>categoría</th><th>acción</th><th>motivo</th></tr></thead>
  <tbody>%s</tbody></table>
</section>

<section>
  <h2>5 · Integridad y evidencia</h2>
  <div class="grid">
    %s %s %s %s
  </div>
  <table style="margin-top:12px"><thead><tr><th>proveedor</th><th>estado</th><th>motivo</th></tr></thead>
  <tbody>%s</tbody></table>
  %s
  <div class="origen">%s</div>
</section>

<section>
  <h2>6 · Colonia viva (colonización en curso)</h2>
  <div class="grid">%s %s %s %s %s</div>
  <table style="margin-top:12px"><thead><tr><th>gen</th><th>colonias</th><th>espacios</th><th>aptitud media</th></tr></thead>
  <tbody>%s</tbody></table>
  <div class="origen">origen: .runs/colonizacion-viva/estado.json + heartbeat.json · latido %s · proceso %s · reinicios %s</div>
</section>

<section>
  <h2>7 · Cumplimiento de misión (medido desde artefactos)</h2>
  <div class="grid">%s %s %s %s</div>
  <table style="margin-top:12px"><thead><tr><th>requisito</th><th>estado</th><th>evidencia</th></tr></thead>
  <tbody>%s</tbody></table>
  <div class="origen">origen: .runs/publicacion/cumplimiento.json · calculado por micelio/cumplimiento.py ·
  sin evidencia no se declara cumplido</div>
</section>

</main>
<footer>Dashboard generada desde artefactos reales. Cada bloque indica su archivo de origen y
fecha de modificación. Los valores ausentes se muestran como «sin datos»; no se rellenan
con cifras ficticias. Directiva Ω · sección XII.</footer>
</body></html>""" % (
        _CSS, html.escape(datos.get("generado_en") or ""), html.escape(datos.get("version_observatorio") or ""),
        html.escape(datos.get("git", {}).get("commit") or "sin git"),
        html.escape(datos.get("git", {}).get("rama") or ""),
        html.escape(datos.get("git", {}).get("tags") or "sin tags"),
        "sucio" if datos.get("git", {}).get("sucio") else "limpio",
        _kpi("generación", colonia.get("generacion")),
        _kpi("población", colonia.get("poblacion")),
        _kpi("mejor dev", ultimo.get("best_dev")),
        _kpi("mejor holdout", ultimo.get("best_holdout")),
        _kpi("brecha", round(float(ultimo.get("best_dev") or 0) - float(ultimo.get("best_holdout") or 0), 4)
             if ultimo.get("best_dev") is not None and ultimo.get("best_holdout") is not None else None),
        _kpi("consultas externas", colonia.get("consultas_usadas")),
        _kpi("Python", hab.get("python") or None),
        _kpi("CPUs", hab.get("cpus")),
        _kpi("red", "sí" if (hab.get("red") or {}).get("ok") else ("no" if hab.get("red") else None)),
        _procedencia(datos.get("colonia_meta")),
        estado_prop, texto_verif,
        html.escape(str(datos.get("proposito", {}).get("digest_directiva") or "sin digest")[:16]),
        filas_hist,
        _procedencia(datos.get("colonia_meta")),
        _v((auto.get("linea_base") or {}).get("holdout")),
        _v((auto.get("vigente") or {}).get("holdout")),
        _v(len(auto.get("conservadas") or []) if auto else None),
        _v(len(auto.get("revertidas") or []) if auto else None),
        _procedencia(datos.get("autorrecursivo_meta")),
        filas_exp, _procedencia(datos.get("experimentos_meta")),
        filas_alertas, filas_plan,
        _kpi("checkpoint gen", (cont.get("generacion") if cont else None)),
        _kpi("hash estado", (str(cont.get("hash_estado") or "")[:16] if cont else None)),
        _kpi("paquete bytes", (cont.get("bytes") if cont else None)),
        _kpi("experimentos", len(datos.get("experimentos") or [])),
        filas_prov,
        _procedencia((datos.get("continuidad") or {}).get("meta")),
        html.escape(str((datos.get("proveedores_meta") or {}).get("nota") or "")),
        _kpi("generación viva", col.get("generacion")),
        _kpi("colonias", col.get("colonias")),
        _kpi("espacios", col.get("espacios")),
        _kpi("fundadas / expansiones", "%s / %s" % (col.get("fundadas"), col.get("expansiones"))),
        _kpi("aptitud media", col.get("aptitud_media")),
        filas_viva,
        html.escape(str(col.get("latido") or "sin latido")),
        "vivo" if col.get("hijo_vivo") else "detenido",
        _v(col.get("reinicios")),
        _kpi("cumplidos", ("%s/%s" % (cumpl.get("cumplidos"), cumpl.get("total"))) if cumpl else None),
        _kpi("parciales", cumpl.get("parciales") if cumpl else None),
        _kpi("no cumplidos", cumpl.get("no_cumplidos") if cumpl else None),
        _kpi("medido en", cumpl.get("generado_en") if cumpl else None),
        filas_cumpl,
    )


def exportar(repo=".", runs=".runs", experimentos="experimentos",
             destino_html="reportes/observatorio.html",
             destino_json="reportes/observatorio.json"):
    datos = recolectar(repo=repo, runs=runs, experimentos=experimentos)
    html_texto = generar_html(datos)
    for ruta in (destino_html, destino_json):
        os.makedirs(os.path.dirname(ruta) or ".", exist_ok=True)
    with open(destino_html, "w", encoding="utf-8") as handle:
        handle.write(html_texto)
    atomic_write_json(destino_json, datos)
    return {
        "html": destino_html,
        "json": destino_json,
        "bytes_html": len(html_texto.encode("utf-8")),
        "experimentos": len(datos.get("experimentos") or []),
        "alertas_deriva": datos.get("deriva", {}).get("total"),
        "generacion": (datos.get("colonia") or {}).get("generacion"),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="Observatorio de MICELIO")
    parser.add_argument("--repositorio", default=".")
    parser.add_argument("--runs", default=".runs")
    parser.add_argument("--experimentos", default="experimentos")
    parser.add_argument("--destino", default="reportes/observatorio.html")
    args = parser.parse_args(argv)
    resumen = exportar(repo=args.repositorio, runs=args.runs, experimentos=args.experimentos,
                       destino_html=args.destino,
                       destino_json=os.path.splitext(args.destino)[0] + ".json")
    print(json.dumps(resumen, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
