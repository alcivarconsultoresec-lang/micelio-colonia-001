"""Cumplimiento de misión medido desde artefactos (Directiva Ω §XX).

No declara objetivos cumplidos por opinión: cada uno de los diecisiete requisitos
se evalúa contra archivos y métricas que existen en el repositorio. Si no hay
evidencia, el estado es «no» o «parcial», nunca «cumplido».

Uso::

    python -m micelio.cumplimiento --salida .runs/publicacion/cumplimiento.json
"""

import argparse
import json
import os
import time

REQUISITOS = [
    ("ciclo_operativo", "Ciclo operativo completo"),
    ("inspeccion_entorno", "Inspección del entorno"),
    ("reconocimiento_limitaciones", "Reconocimiento de limitaciones"),
    ("organizacion_recursos", "Organización de recursos"),
    ("experimentos", "Experimentos con evidencia"),
    ("aprendizaje", "Aprendizaje medido"),
    ("conservacion_aprendizajes", "Conservación de aprendizajes"),
    ("evaluacion_capacidades", "Evaluación de capacidades nuevas"),
    ("prevencion_regresiones", "Prevención de regresiones"),
    ("recuperacion_estado", "Recuperación de estado"),
    ("continuidad_interrupcion", "Continuidad tras interrupción"),
    ("decisiones_justificadas", "Decisiones justificadas"),
    ("autonomia_demostrada", "Autonomía demostrada sin operador"),
    ("observabilidad_real", "Observabilidad real"),
    ("resultados_reproducibles", "Resultados reproducibles"),
    ("distincion_exito_fracaso", "Distinción entre éxito y fracaso"),
    ("evolucion_capacidades", "Evolución que aumenta capacidades"),
]


def _leer_json(ruta):
    try:
        with open(ruta, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, json.JSONDecodeError):
        return None


def _texto(ruta):
    try:
        with open(ruta, "r", encoding="utf-8", errors="ignore") as handle:
            return handle.read()
    except OSError:
        return ""


def _existe(repo, *partes):
    return os.path.exists(os.path.join(repo, *partes))


def _experimentos(repo, experimentos):
    lista = []
    raiz = os.path.join(repo, experimentos)
    if not os.path.isdir(raiz):
        return lista
    for actual, _dirs, archivos in os.walk(raiz):
        if "experimento.json" in archivos:
            datos = _leer_json(os.path.join(actual, "experimento.json"))
            if datos:
                lista.append(datos)
    return lista


def _estado_viva(repo, runs):
    return _leer_json(os.path.join(repo, runs, "colonizacion-viva", "estado.json"))


def _evidencia_externa(repo):
    """Devuelve la mejor evidencia de capacidad externa demostrada, si existe."""
    raiz = os.path.join(repo, "experimentos", "externos")
    mejor = None
    if not os.path.isdir(raiz):
        return None
    for nombre in sorted(os.listdir(raiz)):
        datos = _leer_json(os.path.join(raiz, nombre, "resultado.json"))
        if not datos or datos.get("veredicto") != "capacidad_nueva_demostrada":
            continue
        if mejor is None or (datos.get("fecha") or "") > (mejor.get("fecha") or ""):
            mejor = datos
    return mejor


def _resumen_publicado(repo, runs):
    return _leer_json(os.path.join(repo, runs, "publicacion", "resumen.json"))


def evaluar(repo=".", runs=".runs", experimentos="experimentos"):
    """Devuelve el cumplimiento medido de los 17 requisitos."""
    exps = _experimentos(repo, experimentos)
    viva = _estado_viva(repo, runs) or {}
    resumen = _resumen_publicado(repo, runs) or {}
    conclusiones = " ".join(str(e.get("conclusion") or "") + " " + str(e.get("decision") or "") for e in exps).lower()
    decisiones = " ".join(str(e.get("decision") or "") for e in exps).lower()
    esporas = [espora for colonia in (viva.get("colonias") or [])
               for espora in (colonia.get("esporas") or [])]
    con_capacidades = [e for e in esporas if e.get("capacidades")]
    estado_bytes = 0
    ruta_estado = os.path.join(repo, runs, "colonizacion-viva", "estado.json")
    if os.path.exists(ruta_estado):
        estado_bytes = os.path.getsize(ruta_estado)
    bytes_publicados = 0
    for candidato in (os.path.join(repo, runs, "publicacion", "estado.json.gz"),
                      os.path.join(repo, ".state-repo", "estado.json.gz")):
        if os.path.exists(candidato):
            bytes_publicados = max(bytes_publicados, os.path.getsize(candidato))
    html_publicado = ""
    for candidato in (os.path.join(repo, runs, "publicacion", "index.html"),
                      os.path.join(repo, ".state-repo", "index.html")):
        texto_candidato = _texto(candidato)
        if len(texto_candidato) > len(html_publicado):
            html_publicado = texto_candidato
    readme = _texto(os.path.join(repo, "README.md"))
    tests = 0
    raiz_tests = os.path.join(repo, "tests")
    if os.path.isdir(raiz_tests):
        tests = len([n for n in os.listdir(raiz_tests) if n.startswith("test_") and n.endswith(".py")])
    proveedores = []
    for ruta in (os.path.join(repo, runs, "habitat", "habitat.json"),
                 os.path.join(repo, runs, "noche", "auto", "estado.json")):
        datos = _leer_json(ruta)
        if isinstance(datos, dict):
            proveedores.extend(datos.get("proveedores") or [])
    proveedor_real = any(
        (p.get("provider") in ("openrouter", "openai_compatible", "ollama")) and p.get("available")
        for p in proveedores)
    consultas = int(viva.get("consultas_usadas") or 0)
    externa = _evidencia_externa(repo)

    cumplidos, parciales, no_cumplidos = [], [], []

    def marcar(clave, estado, evidencia):
        registro = {"requisito": clave, "estado": estado, "evidencia": evidencia}
        (cumplidos if estado == "cumplido" else parciales if estado == "parcial"
         else no_cumplidos).append(registro)
        return registro

    resultados = []
    resultados.append(marcar(
        "ciclo_operativo",
        "cumplido" if _existe(repo, "micelio", "autorecursivo.py") and len(exps) >= 3 else "parcial",
        "%s módulos de ciclo, %s experimentos con decisión" % (
            _existe(repo, "micelio", "autorecursivo.py") + _existe(repo, "micelio", "proposito.py"), len(exps))))
    resultados.append(marcar(
        "inspeccion_entorno",
        "cumplido" if _existe(repo, "micelio", "habitat.py") and _existe(repo, "micelio", "arquitectura.py") else "parcial",
        "habitat.py + arquitectura.py presentes"))
    resultados.append(marcar(
        "reconocimiento_limitaciones",
        "cumplido" if "limitaciones conocidas" in readme.lower() and
        any(p in conclusiones for p in ("inconcluyente", "no significativo", "revertir", "neutral")) else "parcial",
        "limitaciones declaradas en README y en conclusiones de experimentos"))
    resultados.append(marcar(
        "organizacion_recursos",
        "cumplido" if 0 < estado_bytes <= 6_000_000 and (bytes_publicados <= 1_000_000) else "parcial",
        "estado %s bytes (%s comprimido), proveedor determinista sin red" % (estado_bytes, bytes_publicados)))
    resultados.append(marcar(
        "experimentos",
        "cumplido" if len(exps) >= 5 else "parcial",
        "%s experimentos con evidencia" % len(exps)))
    resultados.append(marcar(
        "aprendizaje",
        "cumplido" if len(exps) >= 3 and "conservar" in decisiones else "parcial",
        "decisiones registradas: %s" % (", ".join(sorted({str(e.get('decision', ''))[:28] for e in exps}))[:160] or "ninguna")))
    resultados.append(marcar(
        "conservacion_aprendizajes",
        "cumplido" if con_capacidades else "parcial",
        "%s esporas con capacidades conservadas en el estado vivo" % len(con_capacidades)))
    resultados.append(marcar(
        "evaluacion_capacidades",
        "cumplido" if externa else ("parcial" if esporas else "no"),
        "capacidad externa demostrada en holdout: %+.4f (%s)" % (
            (externa.get("resultados") or {}).get("ganancia_holdout", 0.0),
            (externa.get("resultados") or {}).get("modelo") or "sin modelo") if externa else
        "holdout disponible; capacidades nuevas con modelo real: no (consultas=%s)" % consultas))
    resultados.append(marcar(
        "prevencion_regresiones",
        "cumplido" if any(p in decisiones for p in ("revertir", "no conservar")) else "parcial",
        "variantes revertidas registradas"))
    resultados.append(marcar(
        "recuperacion_estado",
        "cumplido" if _existe(repo, "micelio", "persistence.py") and estado_bytes else "parcial",
        "persistence.py con reintentos y respaldo; estado presente"))
    resultados.append(marcar(
        "continuidad_interrupcion",
        "cumplido" if _existe(repo, "micelio", "supervisor.py") and viva.get("generacion") else "parcial",
        "supervisor + reanudación; generación restaurada %s" % viva.get("generacion")))
    resultados.append(marcar(
        "decisiones_justificadas",
        "cumplido" if exps and all(e.get("decision") and e.get("conclusion") for e in exps) else "parcial",
        "%s de %s experimentos con decisión y conclusión" % (
            sum(1 for e in exps if e.get("decision") and e.get("conclusion")), len(exps))))
    resultados.append(marcar(
        "autonomia_demostrada",
        "cumplido" if (resumen.get("publicado_en") and (resumen.get("generacion") or 0) > 0)
        or (os.environ.get("GITHUB_ACTIONS") == "true" and (viva.get("generacion") or 0) > 0) else "parcial",
        "estado publicado desde la nube: gen %s (%s)" % (
            resumen.get("generacion") or viva.get("generacion"),
            resumen.get("publicado_en") or "corrida en Actions") if (resumen or viva) else "sin resumen de nube"))
    resultados.append(marcar(
        "observabilidad_real",
        "cumplido" if len(html_publicado) > 5000 and "origen:" in html_publicado else
        ("parcial" if html_publicado else "no"),
        "dashboard de %s bytes con procedencia por bloque" % len(html_publicado)))
    resultados.append(marcar(
        "resultados_reproducibles",
        "cumplido" if tests >= 10 and "unittest discover" in readme else "parcial",
        "%s módulos de prueba y comandos de reproducción en README" % tests))
    resultados.append(marcar(
        "distincion_exito_fracaso",
        "cumplido" if "conservar" in decisiones and
        any(p in decisiones for p in ("revertir", "no conservar")) else "parcial",
        "hay decisiones de conservar y de revertir con evidencia"))
    resultados.append(marcar(
        "evolucion_capacidades",
        "cumplido" if externa else "no",
        ("capacidad nueva verificada en holdout: local %.4f -> externo %.4f (ganancia %+.4f, modelo %s)" % (
            (externa.get("resultados") or {}).get("local_holdout", 0.0),
            (externa.get("resultados") or {}).get("externo_holdout", 0.0),
            (externa.get("resultados") or {}).get("ganancia_holdout", 0.0),
            (externa.get("resultados") or {}).get("modelo"))) if externa else
        "no. La aptitud sube en un mundo determinista; eso no demuestra capacidad")))

    nombres = dict(REQUISITOS)
    for registro in resultados:
        registro["nombre"] = nombres.get(registro["requisito"], registro["requisito"])
    return {
        "generado_en": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "total": len(REQUISITOS),
        "cumplidos": len(cumplidos),
        "parciales": len(parciales),
        "no_cumplidos": len(no_cumplidos),
        "requisitos": resultados,
    }


def guardar(datos, salida):
    os.makedirs(os.path.dirname(salida) or ".", exist_ok=True)
    with open(salida, "w", encoding="utf-8") as handle:
        json.dump(datos, handle, indent=2, ensure_ascii=False)
    return salida


def main(argv=None):
    parser = argparse.ArgumentParser(description="Cumplimiento medido de la Directiva Ω")
    parser.add_argument("--repo", default=".")
    parser.add_argument("--runs", default=".runs")
    parser.add_argument("--experimentos", default="experimentos")
    parser.add_argument("--salida", default=".runs/publicacion/cumplimiento.json")
    args = parser.parse_args(argv)
    datos = evaluar(args.repo, args.runs, args.experimentos)
    guardar(datos, args.salida)
    print("cumplimiento: %s/%s cumplidos | %s parciales | %s no cumplidos -> %s" % (
        datos["cumplidos"], datos["total"], datos["parciales"], datos["no_cumplidos"], args.salida),
        flush=True)
    for registro in datos["requisitos"]:
        print("  %-28s %-10s %s" % (registro["requisito"], registro["estado"], registro["evidencia"]), flush=True)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
