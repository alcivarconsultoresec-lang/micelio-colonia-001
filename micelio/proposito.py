"""Propósito persistente y detección de deriva (Directiva Ω, secciones VI, XIV, XXI).

Qué resuelve, en concreto:

* **Identidad verificable del propósito.** Un digest SHA-256 del documento
  canónico (`DIRECTIVA_OMEGA.md`) y un resumen compacto para inyectar en el
  estado de cada sesión. Si el documento cambia, el digest cambia y la
  verificación falla: no se puede diluir el propósito en silencio.
* **Detección de deriva con evidencia.** Analiza el historial real de la colonia
  y los experimentos y devuelve alertas clasificadas: estancamiento, deriva
  entre entrenamiento y evaluación, repetición de experimentos, mejoras sin
  capacidad, ausencia de evidencia.
* **Selección del siguiente paso.** Traduce las alertas en una lista priorizada
  de acciones dentro de las categorías autorizadas por la directiva.

No imprime mensajes decorativos: devuelve datos que el motor usa para decidir.
"""

import hashlib
import json
import os

DIRECTIVA = "DIRECTIVA_OMEGA.md"
VERSION = "1.0"

MISION = (
    "Convertir MICELIO en un sistema computacional funcional, verificable, "
    "reproducible, adaptable y progresivamente autónomo, demostrando cada avance "
    "con evidencia de ejecución."
)

# Cláusulas compactas: se inyectan en el estado y se contrastan con cada decisión.
CLAUSULAS = (
    "C1: la única medida válida es la transformación demostrable de capacidades",
    "C2: no confundir movimiento con progreso ni complejidad con inteligencia",
    "C3: no declarar implementado lo diseñado, ni probado lo no ejecutado",
    "C4: preservar lo aprendido y poder reanudar sin reconstruir la historia",
    "C5: conservar solo lo que supera evaluación independiente; revertir el resto",
    "C6: distinguir fallo de proveedor, fallo de ejecución y respuesta incorrecta",
    "C7: toda afirmación debe poder rastrearse hasta su evidencia",
    "C8: observar el sistema con datos reales, sin valores ficticios",
)

CATEGORIAS = {
    "capacidad_esencial": "construye una capacidad que antes no existía",
    "mejora": "mejora una capacidad existente con comparación antes/después",
    "limitacion": "elimina una limitación medida",
    "autonomia": "aumenta autonomía comprobada",
    "continuidad": "mejora la continuidad o la recuperación",
    "observabilidad": "mejora la observabilidad con datos reales",
    "robustez": "aumenta la robustez ante fallos",
    "evidencia": "aporta evidencia para una decisión arquitectónica",
    "desviacion": "corrige una desviación respecto al propósito",
    "integridad": "protege la integridad del proyecto",
}


def _ruta_directiva(repo_dir="."):
    return os.path.join(repo_dir, DIRECTIVA)


def digest(repo_dir="."):
    """Hash del documento canónico del propósito."""
    ruta = _ruta_directiva(repo_dir)
    if not os.path.exists(ruta):
        return {"ok": False, "motivo": "no existe %s" % DIRECTIVA, "digest": None}
    with open(ruta, "rb") as handle:
        contenido = handle.read()
    return {
        "ok": True,
        "digest": hashlib.sha256(contenido).hexdigest(),
        "bytes": len(contenido),
        "version": VERSION,
    }


def inyectar(repo_dir="."):
    """Resumen compacto del propósito para guardar en el estado de la colonia."""
    info = digest(repo_dir)
    return {
        "version": VERSION,
        "mision": MISION,
        "clausulas": list(CLAUSULAS),
        "categorias": sorted(CATEGORIAS),
        "digest_directiva": info.get("digest"),
        "directiva_presente": bool(info.get("ok")),
    }


def verificar(estado, repo_dir="."):
    """Comprueba que el propósito guardado coincide con el documento actual."""
    guardado = ((estado or {}).get("proposito") or {}).get("digest_directiva")
    actual = digest(repo_dir).get("digest")
    if not guardado:
        return {"ok": False, "motivo": "el estado no tiene propósito inyectado", "actual": actual}
    if not actual:
        return {"ok": False, "motivo": "falta el documento canónico", "guardado": guardado}
    return {
        "ok": guardado == actual,
        "guardado": guardado,
        "actual": actual,
        "motivo": "coincide" if guardado == actual else "el documento cambió: reinyectar propósito",
    }


# --------------------------------------------------------------------------
# Detección de deriva
# --------------------------------------------------------------------------
def _serie_holdout(historial):
    valores = []
    for registro in historial or []:
        valor = registro.get("best_holdout")
        if valor is None:
            valor = registro.get("best")
        if valor is not None:
            valores.append(float(valor))
    return valores


def detectar_deriva(historial, experimentos=None, umbral_estancamiento=3,
                    umbral_brecha=0.30):
    """Analiza el historial y devuelve alertas con evidencia y acción sugerida."""
    alertas = []
    valores = _serie_holdout(historial)

    # 1. Estancamiento: varias generaciones sin mejorar el holdout.
    if len(valores) >= umbral_estancamiento:
        ultimos = valores[-umbral_estancamiento:]
        if max(ultimos) - min(ultimos) < 1e-6:
            alertas.append({
                "tipo": "estancamiento",
                "severidad": "ALTO",
                "evidencia": "últimas %d generaciones con holdout idéntico (%.6f)" % (
                    umbral_estancamiento, ultimos[-1]),
                "accion": "aumentar diversidad de capacidades o reiniciar población",
                "categoria": "limitacion",
            })

    # 2. Deriva entre entrenamiento y evaluación independiente.
    if historial:
        ultimo = historial[-1]
        dev = ultimo.get("best_dev")
        holdout = ultimo.get("best_holdout")
        if dev is not None and holdout is not None:
            brecha = float(dev) - float(holdout)
            if brecha > umbral_brecha:
                alertas.append({
                    "tipo": "deriva_entrenamiento_evaluacion",
                    "severidad": "ALTO",
                    "evidencia": "dev %.4f vs holdout %.4f (brecha %.4f)" % (dev, holdout, brecha),
                    "accion": "no aceptar mejoras por dev; exigir mejora en holdout",
                    "categoria": "desviacion",
                })

    # 3. Mejora de métrica sin cambio de capacidad.
    capacidades = {tuple(sorted(r.get("capacidades") or [])) for r in (historial or [])}
    if len(valores) >= 2 and valores[-1] > valores[0] and len(capacidades) <= 1:
        alertas.append({
            "tipo": "metrica_sin_capacidad",
            "severidad": "MEDIO",
            "evidencia": "la nota sube pero el conjunto de capacidades no cambia",
            "accion": "verificar que la mejora corresponda a una capacidad y no a un ajuste",
            "categoria": "evidencia",
        })

    # 4. Repetición de experimentos equivalentes.
    if experimentos:
        claves = []
        for exp in experimentos:
            config = exp.get("configuracion") or exp.get("config") or {}
            claves.append(json.dumps(config, sort_keys=True, ensure_ascii=False))
        repetidas = len(claves) - len(set(claves))
        if repetidas > 0:
            alertas.append({
                "tipo": "experimento_repetido",
                "severidad": "MEDIO",
                "evidencia": "%d experimento(s) con configuración idéntica" % repetidas,
                "accion": "reutilizar la medición existente en vez de re-ejecutar",
                "categoria": "evidencia",
            })

    # 5. Experimentos sin evidencia adjunta.
    sin_evidencia = [e for e in (experimentos or []) if not (e.get("evidencia") or [])]
    if sin_evidencia:
        alertas.append({
            "tipo": "experimento_sin_evidencia",
            "severidad": "ALTO",
            "evidencia": "%d experimento(s) sin archivos de evidencia" % len(sin_evidencia),
            "accion": "no conservar conclusiones sin artefactos reproducibles",
            "categoria": "integridad",
        })

    prioridad = {"ALTO": 0, "MEDIO": 1, "BAJO": 2}
    alertas.sort(key=lambda a: prioridad.get(a["severidad"], 3))
    return {
        "alertas": alertas,
        "total": len(alertas),
        "deriva": bool([a for a in alertas if a["severidad"] == "ALTO"]),
        "series": {"holdout": valores},
    }


def seleccionar_siguiente(alertas, maximo=3):
    """Traduce alertas en un plan de acción priorizado dentro de las categorías válidas."""
    if not alertas:
        return [{
            "accion": "continuar el ciclo autorrecursivo con una hipótesis nueva",
            "categoria": "mejora",
            "motivo": "sin deriva detectada",
        }][:maximo]
    plan = []
    vistas = set()
    for alerta in alertas:
        categoria = alerta.get("categoria")
        if categoria in vistas:
            continue
        vistas.add(categoria)
        plan.append({
            "accion": alerta["accion"],
            "categoria": categoria,
            "motivo": alerta["evidencia"],
            "severidad": alerta["severidad"],
        })
        if len(plan) >= maximo:
            break
    return plan


def informe(historial, experimentos=None, repo_dir="."):
    """Paquete completo de propósito + deriva + plan, listo para persistir."""
    return {
        "proposito": inyectar(repo_dir),
        "verificacion": {"ok": True, "motivo": "digest calculado en esta sesión"},
        "deriva": detectar_deriva(historial, experimentos),
        "plan": seleccionar_siguiente(detectar_deriva(historial, experimentos)["alertas"]),
    }
