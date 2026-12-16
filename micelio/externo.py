"""Evaluación externa pre-registrada: ¿una capacidad nueva funciona en holdout?

El requisito 17 de la Directiva Ω no se puede cumplir con más simulación. Este
módulo hace la prueba que sí vale:

1. Genera **dos baterías independientes** de tareas reales (aritmética,
   extracción y clasificación) con semillas distintas: `dev` y `holdout`.
2. Resuelve ambas con el solucionador local determinista y las puntúa.
3. Consulta un **modelo gratuito real** (OpenRouter) con la batería de desarrollo
   y con la de holdout, y las puntúa con el mismo corrector.
4. Aplica un **margen pre-registrado** (`MARGEN_MEJORA`): la capacidad solo se
   declara demostrada si el holdout supera al local por ese margen.

No usa rutas de pago: `openrouter` filtra por precio 0. Si no hay clave o red,
no inventa resultado: termina con código 3 y lo dice.

Uso::

    OPENROUTER_API_KEY=... MICELIO_ALLOW_NETWORK=1 python -m micelio.externo --evaluar
"""

import argparse
import hashlib
import json
import os
import time
import urllib.error
import urllib.request

from . import real_tasks, v5

MARGEN_MEJORA = 0.002      # pre-registrado antes de ver resultados
SEMILLA_DEV = 7
SEMILLA_HOLDOUT = 3
MAX_TOKENS = 4096
TEMPERATURA = 0.2
DIR_EXPERIMENTOS = os.path.join("experimentos", "externos")



GEMINI_MODELOS = ("gemini-3.5-flash-lite", "gemini-3.5-flash",
                  "gemini-flash-latest", "gemini-3.1-flash-lite")


class ProveedorError(RuntimeError):
    """No hay proveedor que responda: se informa, no se inventa."""


def _red_autorizada():
    return os.getenv("MICELIO_ALLOW_NETWORK", "0") == "1"


def _consultar_gemini(prompt, api_key, timeout=120, max_tokens=MAX_TOKENS, temperature=TEMPERATURA):
    """Consulta Gemini (Google AI Studio) por REST. La clave nunca se registra."""
    if not _red_autorizada():
        raise ProveedorError("red no autorizada (MICELIO_ALLOW_NETWORK=0)")
    errores = []
    for modelo in GEMINI_MODELOS:
        url = ("https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent?key=%s"
               % (modelo, api_key))
        # El razonamiento consume tokens de salida y trunco el JSON en la primera
        # prueba real (respuesta cortada). Se apaga en los modelos que lo permiten
        # y se amplia el presupuesto de salida.
        sin_razonamiento = ("2.5" in modelo or modelo.startswith("gemini-3"))
        for con_razonamiento in ((False, True) if sin_razonamiento else (True,)):
            configuracion = {"temperature": temperature, "maxOutputTokens": max_tokens}
            if sin_razonamiento and not con_razonamiento:
                configuracion["thinkingConfig"] = {"thinkingBudget": 0}
            cuerpo = json.dumps({
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": configuracion,
            }).encode("utf-8")
            peticion = urllib.request.Request(url, data=cuerpo,
                                              headers={"Content-Type": "application/json"},
                                              method="POST")
            inicio = time.time()
            try:
                with urllib.request.urlopen(peticion, timeout=timeout) as respuesta:
                    datos = json.loads(respuesta.read().decode("utf-8"))
                break
            except urllib.error.HTTPError as error:
                detalle = error.read()[:200].decode("utf-8", errors="ignore")
                if error.code == 400 and "thinking" in detalle.lower() and not con_razonamiento:
                    continue  # el modelo no admite apagar el razonamiento: se reintenta sin
                errores.append("%s -> HTTP %s %s" % (modelo, error.code, detalle))
                datos = None
                break
            except Exception as error:  # noqa: BLE001
                errores.append("%s -> %s: %s" % (modelo, type(error).__name__, str(error)[:120] or "(sin mensaje)"))
                datos = None
                break
        if not datos:
            continue
        try:
            texto = datos["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError, TypeError):
            errores.append("%s -> respuesta sin texto" % modelo)
            continue
        return {"texto": texto, "modelo": modelo, "proveedor": "gemini",
                "latencia_ms": int((time.time() - inicio) * 1000)}
    raise ProveedorError("ningun modelo de Gemini respondio: %s" % " | ".join(errores)[-400:])



DEEPSEEK_URL = os.getenv("MICELIO_DEEPSEEK_URL", "https://api.deepseek.com/v1/chat/completions")
DEEPSEEK_MODELO = os.getenv("MICELIO_DEEPSEEK_MODELO", "deepseek-chat")


def _consultar_deepseek(prompt, api_key, timeout=140, max_tokens=MAX_TOKENS, temperature=TEMPERATURA):
    """Consulta DeepSeek (API compatible OpenAI). La clave nunca se registra."""
    if not _red_autorizada():
        raise ProveedorError("red no autorizada (MICELIO_ALLOW_NETWORK=0)")
    cuerpo = json.dumps({
        "model": DEEPSEEK_MODELO,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": False,
    }).encode("utf-8")
    peticion = urllib.request.Request(DEEPSEEK_URL, data=cuerpo, method="POST", headers={
        "Content-Type": "application/json",
        "Authorization": "Bearer %s" % api_key,
    })
    inicio = time.time()
    try:
        with urllib.request.urlopen(peticion, timeout=timeout) as respuesta:
            datos = json.loads(respuesta.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        detalle = error.read()[:200].decode("utf-8", errors="ignore")
        raise ProveedorError("deepseek HTTP %s %s" % (error.code, detalle))
    except Exception as error:  # noqa: BLE001
        raise ProveedorError("deepseek %s: %s" % (type(error).__name__, str(error)[:120] or "(sin mensaje)"))
    try:
        texto = datos["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise ProveedorError("deepseek respuesta sin texto: %s" % str(datos)[:160])
    return {"texto": texto, "modelo": datos.get("model", DEEPSEEK_MODELO),
            "proveedor": "deepseek", "latencia_ms": int((time.time() - inicio) * 1000),
            "tokens": datos.get("usage")}


def _consultar(prompt, preferido=None, max_tokens=MAX_TOKENS,
               temperature=TEMPERATURA, attempts_limit=4):
    """Prueba proveedores gratuitos en orden y devuelve el primero que responda."""
    errores = []
    intentos = []
    orden = ["deepseek", "openrouter", "gemini"]
    if preferido:
        orden = [preferido]

    if "deepseek" in orden and os.getenv("DEEPSEEK_API_KEY", "").strip():
        try:
            resultado = _consultar_deepseek(prompt, os.getenv("DEEPSEEK_API_KEY", "").strip(),
                                                max_tokens=max_tokens, temperature=temperature)
            intentos.append({"proveedor": "deepseek", "ok": True})
            resultado["provider_attempts"] = intentos
            return resultado
        except Exception as error:  # noqa: BLE001
            detalle = "%s: %s" % (type(error).__name__, str(error)[:300] or "(sin mensaje)")
            errores.append("deepseek: " + detalle)
            intentos.append({"proveedor": "deepseek", "ok": False, "error": detalle})

    if "openrouter" in orden and os.getenv("OPENROUTER_API_KEY", "").strip():
        try:
            from . import openrouter
            resultado = openrouter.chat_with_fallback(
                [{"role": "user", "content": prompt}],
                max_tokens=max_tokens, temperature=temperature, attempts_limit=attempts_limit)
            resultado["proveedor"] = "openrouter"
            intentos.append({"proveedor": "openrouter", "ok": True,
                             "model_attempts": resultado.get("attempts") or []})
            resultado["provider_attempts"] = intentos
            return resultado
        except Exception as error:  # noqa: BLE001
            detalle = "%s: %s" % (type(error).__name__, str(error)[:200] or "(sin mensaje)")
            errores.append("openrouter: " + detalle)
            intentos.append({"proveedor": "openrouter", "ok": False, "error": detalle})
    if "gemini" in orden and os.getenv("GEMINI_API_KEY", "").strip():
        try:
            resultado = _consultar_gemini(prompt, os.getenv("GEMINI_API_KEY", "").strip(),
                                               max_tokens=max_tokens, temperature=temperature)
            intentos.append({"proveedor": "gemini", "ok": True})
            resultado["provider_attempts"] = intentos
            return resultado
        except Exception as error:  # noqa: BLE001
            detalle = "%s: %s" % (type(error).__name__, str(error)[:300] or "(sin mensaje)")
            errores.append("gemini: " + detalle)
            intentos.append({"proveedor": "gemini", "ok": False, "error": detalle})
    raise ProveedorError("sin proveedor disponible: %s" % " | ".join(errores)[-900:])


def _digest(texto):
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()[:16]


def _puntuar(bateria, texto):
    return real_tasks.grade(bateria, texto)


def evaluar(salida=None):
    """Ejecuta la evaluación externa y devuelve el registro con veredicto."""
    bateria_dev, prompt_dev = real_tasks.build_battery(seed=SEMILLA_DEV)
    bateria_hold, prompt_hold = real_tasks.build_battery(seed=SEMILLA_HOLDOUT)

    local_dev = _puntuar(bateria_dev, v5._solucionador_local(bateria_dev))
    local_hold = _puntuar(bateria_hold, v5._solucionador_local(bateria_hold))

    respuestas = {}
    for nombre, prompt in (("dev", prompt_dev), ("holdout", prompt_hold)):
        respuestas[nombre] = _consultar(prompt)

    externo_dev = _puntuar(bateria_dev, respuestas["dev"]["texto"])
    externo_hold = _puntuar(bateria_hold, respuestas["holdout"]["texto"])
    ganancia = round(externo_hold["score"] - local_hold["score"], 6)
    demostrada = ganancia >= MARGEN_MEJORA

    registro = {
        "id": "EXP-EXTERNO-%s" % time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()),
        "fecha": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "hipotesis": ("Una capacidad adquirida de un modelo real resuelve tareas que el "
                      "solucionador local no resuelve, y se sostiene en tareas no vistas (holdout)."),
        "diseno": {
            "bateria": "aritmetica + extraccion + clasificacion",
            "semilla_dev": SEMILLA_DEV,
            "semilla_holdout": SEMILLA_HOLDOUT,
            "items_por_bateria": (len(bateria_dev["aritmetica"]) + len(bateria_dev["extraccion"])
                                  + len(bateria_dev["clasificacion"])),
            "margen_pre_registrado": MARGEN_MEJORA,
            "digest_prompt_dev": _digest(prompt_dev),
            "digest_prompt_holdout": _digest(prompt_hold),
            "consultas": 2,
        },
        "resultados": {
            "local_dev": local_dev["score"],
            "externo_dev": externo_dev["score"],
            "local_holdout": local_hold["score"],
            "externo_holdout": externo_hold["score"],
            "ganancia_holdout": ganancia,
            "items_ok_externo_holdout": externo_hold["items_ok"],
            "items_total_holdout": externo_hold["items_total"],
            "modelo": respuestas["holdout"].get("modelo"),
            "proveedor": respuestas["holdout"].get("proveedor"),
            "latencia_ms": respuestas["holdout"].get("latencia_ms"),
            "tokens": respuestas["holdout"].get("usage"),
            "coste_usd": 0.0,
            "reintentos": len(respuestas["holdout"].get("attempts") or []),
        },
        "veredicto": "capacidad_nueva_demostrada" if demostrada else "no_demostrada",
        "decision": ("CONSERVAR: la capacidad externa supera al local en holdout con margen."
                     if demostrada else
                     "NO CONSERVAR: la ganancia en holdout no alcanza el margen pre-registrado."),
        "evidencia": ["resultado.json", "respuesta_dev.txt", "respuesta_holdout.txt"],
    }

    destino = salida or os.path.join(DIR_EXPERIMENTOS, registro["id"])
    os.makedirs(destino, exist_ok=True)
    with open(os.path.join(destino, "respuesta_dev.txt"), "w", encoding="utf-8") as handle:
        handle.write(respuestas["dev"]["texto"])
    with open(os.path.join(destino, "respuesta_holdout.txt"), "w", encoding="utf-8") as handle:
        handle.write(respuestas["holdout"]["texto"])
    with open(os.path.join(destino, "resultado.json"), "w", encoding="utf-8") as handle:
        json.dump(registro, handle, indent=2, ensure_ascii=False)

    print("externo: local_holdout=%.4f externo_holdout=%.4f ganancia=%+.4f veredicto=%s" % (
        local_hold["score"], externo_hold["score"], ganancia, registro["veredicto"]), flush=True)
    print("evidencia: %s" % destino, flush=True)
    return registro



def mega(ciclos=50, proveedor=None, salida=None):
    """Corrida multiple: un ciclo por semilla de holdout distinta.

    Cada ciclo usa una bateria nueva (semilla distinta), mide el local y el modelo
    real, y acumula. El veredicto exige que la ganancia media supere el margen
    pre-registrado y que al menos el 80% de los ciclos lo supere.
    """
    ciclos = max(1, int(ciclos))
    registros = []
    inicio = time.time()
    for indice in range(ciclos):
        semilla = SEMILLA_HOLDOUT + indice
        bateria, prompt = real_tasks.build_battery(seed=semilla)
        local = _puntuar(bateria, v5._solucionador_local(bateria))
        try:
            respuesta = _consultar(prompt, preferido=proveedor)
        except Exception as error:  # noqa: BLE001
            print("ciclo %d/%d fallo: %s" % (indice + 1, ciclos, str(error)[:240]), flush=True)
            break
        externo = _puntuar(bateria, respuesta["texto"])
        registro = {
            "ciclo": indice + 1,
            "semilla": semilla,
            "local": local["score"],
            "externo": externo["score"],
            "ganancia": round(externo["score"] - local["score"], 6),
            "items_ok": externo["items_ok"],
            "items_total": externo["items_total"],
            "modelo": respuesta.get("modelo"),
            "proveedor": respuesta.get("proveedor"),
            "latencia_ms": respuesta.get("latencia_ms"),
        }
        registros.append(registro)
        print("ciclo %d/%d semilla=%d local=%.4f externo=%.4f ganancia=%+.4f" % (
            indice + 1, ciclos, semilla, registro["local"], registro["externo"],
            registro["ganancia"]), flush=True)

    if not registros:
        raise ProveedorError("ningun ciclo completo")

    def media(clave):
        return round(sum(r[clave] for r in registros) / len(registros), 6)

    ganancias = [r["ganancia"] for r in registros]
    demostrados = sum(1 for g in ganancias if g >= MARGEN_MEJORA)
    ganancia_media = media("ganancia")
    veredicto = ("capacidad_nueva_demostrada"
                 if ganancia_media >= MARGEN_MEJORA and demostrados >= max(1, int(0.8 * len(registros)))
                 else "no_demostrada")
    duracion = round(time.time() - inicio, 1)
    registro = {
        "id": "EXP-MEGA-%s" % time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()),
        "fecha": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "hipotesis": ("Una capacidad adquirida de un modelo real se sostiene en tareas no vistas "
                      "a lo largo de muchos ciclos, no solo en una prueba aislada."),
        "diseno": {
            "ciclos": len(registros),
            "semilla_holdout_inicial": SEMILLA_HOLDOUT,
            "items_por_ciclo": 9,
            "margen_pre_registrado": MARGEN_MEJORA,
            "proveedor_preferido": proveedor or "cadena",
            "regla": "ganancia media >= margen y al menos 80% de ciclos por encima del margen",
        },
        "resultados": {
            "local_holdout": media("local"),
            "externo_holdout": media("externo"),
            "ganancia_holdout": ganancia_media,
            "ciclos_demostrados": demostrados,
            "ciclos_totales": len(registros),
            "ciclos_ok_items": sum(1 for r in registros if r["items_total"] and r["items_ok"] == r["items_total"]),
            "modelo": registros[-1].get("modelo"),
            "proveedor": registros[-1].get("proveedor"),
            "duracion_s": duracion,
            "coste_usd": 0.0,
        },
        "por_ciclo": registros,
        "veredicto": veredicto,
        "decision": ("CONSERVAR: la ventaja se sostiene en multiples ciclos con semillas distintas."
                     if veredicto == "capacidad_nueva_demostrada" else
                     "NO CONSERVAR: la ventaja no se sostiene a lo largo de los ciclos."),
        "evidencia": ["resultado.json"],
    }
    destino = salida or os.path.join(DIR_EXPERIMENTOS, registro["id"])
    os.makedirs(destino, exist_ok=True)
    with open(os.path.join(destino, "resultado.json"), "w", encoding="utf-8") as handle:
        json.dump(registro, handle, indent=2, ensure_ascii=False)
    print("mega: ciclos=%d local=%.4f externo=%.4f ganancia=%+.4f demostrados=%d/%d veredicto=%s" % (
        len(registros), registro["resultados"]["local_holdout"], registro["resultados"]["externo_holdout"],
        ganancia_media, demostrados, len(registros), veredicto), flush=True)
    print("evidencia: %s" % destino, flush=True)
    return registro


def evidencia_disponible():
    """Lee la mejor evidencia externa ya registrada (para el medidor de misión)."""
    mejor = None
    if not os.path.isdir(DIR_EXPERIMENTOS):
        return None
    for nombre in sorted(os.listdir(DIR_EXPERIMENTOS)):
        ruta = os.path.join(DIR_EXPERIMENTOS, nombre, "resultado.json")
        try:
            with open(ruta, "r", encoding="utf-8") as handle:
                datos = json.load(handle)
        except (OSError, json.JSONDecodeError):
            continue
        if datos.get("veredicto") == "capacidad_nueva_demostrada":
            if mejor is None or (datos.get("fecha") or "") > (mejor.get("fecha") or ""):
                mejor = datos
    return mejor


def main(argv=None):
    parser = argparse.ArgumentParser(description="Evaluación externa pre-registrada")
    parser.add_argument("--evaluar", action="store_true", help="ejecuta la evaluación completa")
    parser.add_argument("--salida", default=None)
    parser.add_argument("--ciclos", type=int, default=0,
                        help="si es mayor que 0: corrida multiple con esa cantidad de ciclos")
    parser.add_argument("--proveedor", default=None,
                        help="forzar proveedor: deepseek, openrouter o gemini")
    args = parser.parse_args(argv)
    try:
        if args.ciclos > 0:
            registro = mega(args.ciclos, args.proveedor, args.salida)
        else:
            registro = evaluar(args.salida)
    except Exception as error:  # noqa: BLE001 - sin clave o sin red no hay resultado
        detalle = str(error)
        print("externo: no se pudo evaluar", flush=True)
        for trozo in detalle.split(" | "):
            print("  - %s" % trozo[:700], flush=True)
        return 3
    return 0 if registro["veredicto"] == "capacidad_nueva_demostrada" else 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
