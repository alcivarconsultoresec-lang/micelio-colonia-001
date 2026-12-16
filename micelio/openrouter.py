"""Cliente de OpenRouter para MICELIO (v4).

Diseño:
* **Solo modelos gratuitos.** Se descarta cualquier modelo cuyo ``pricing`` no sea
  exactamente 0. No existe ruta de pago: si no hay modelos gratuitos, se lanza
  ``ProviderError`` y la colonia sigue con el proveedor determinista.
* **Catálogo dinámico.** Se consulta ``/api/v1/models`` y se cachea en disco
  (sin secretos). El catálogo se refresca cuando caduca o cuando el usuario lo pide.
* **Rodeo de fallos.** Cada llamada prueba una lista ordenada de modelos gratuitos;
  si uno falla (429, 5xx, timeout, respuesta inválida) pasa al siguiente y registra
  el intento. El resultado siempre dice qué modelo intervino.
* **La clave nunca se escribe.** Se lee de ``OPENROUTER_API_KEY`` y no aparece en
  el estado, los informes ni los errores.

Uso de línea de comandos::

    python -m micelio.openrouter --catalog
    python -m micelio.openrouter --probe
"""

import json
import os
import time
import urllib.error
import urllib.request

from .persistence import atomic_write_json, read_json

BASE_URL = "https://openrouter.ai/api/v1"
CATALOG_FILE = os.path.join("data", "openrouter_catalog.json")
CATALOG_TTL_SECONDS = 6 * 3600
DEFAULT_TIMEOUT = float(os.getenv("MICELIO_OPENROUTER_TIMEOUT", "90"))

# Preferencia estable entre modelos gratuitos: primero texto puro y contextos
# grandes. No se fija un modelo único para no depender de su disponibilidad.
PREFERRED_HINTS = (
    # Modelo gratuito ya validado en la misión de adquisición de MICELIO.
    # Se prioriza frente al router genérico, que puede elegir una salida
    # sintácticamente válida pero inútil para la tarea.
    "recursive/flint",
    "google/gemma-4-31b-it",
    "google/gemma-4-26b-a4b-it",
    "openrouter/free",
    "nvidia/nemotron-3-ultra",
    "liquid/lfm-3-1.7b",
    "scaledown/toolcall",
    "particle-ai/particle-1",
)


class ProviderError(RuntimeError):
    """Fallo definitivo del proveedor."""


def _api_key():
    key = os.getenv("OPENROUTER_API_KEY", "").strip()
    if not key:
        raise ProviderError("OPENROUTER_API_KEY no está definida")
    return key


def _request(path, payload=None, api_key=None, timeout=None, method=None):
    url = BASE_URL + path
    data = None
    headers = {
        "User-Agent": "micelio-v4",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://github.com/alcivarconsultoresec-lang/micelio-colonia-001",
        "X-Title": "MICELIO v4",
    }
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
    if api_key:
        headers["Authorization"] = "Bearer " + api_key
    request = urllib.request.Request(url, data=data, headers=headers, method=method or ("POST" if data else "GET"))
    try:
        with urllib.request.urlopen(request, timeout=timeout or DEFAULT_TIMEOUT) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        body = ""
        try:
            body = error.read().decode("utf-8", "replace")[:400]
        except Exception:  # noqa: BLE001
            pass
        raise ProviderError("HTTP %s en %s: %s" % (error.code, path, body))
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise ProviderError("sin respuesta de %s: %s" % (path, error))


# --------------------------------------------------------------------------
# Catálogo
# --------------------------------------------------------------------------
def _is_free(model):
    pricing = model.get("pricing") or {}
    try:
        return float(pricing.get("prompt", 1)) == 0.0 and float(pricing.get("completion", 1)) == 0.0
    except (TypeError, ValueError):
        return False


def _is_text_output(model):
    modality = ((model.get("architecture") or {}).get("modality") or "").lower()
    if not modality:
        return True
    return modality.split("->")[-1].strip() == "text"


def _rank(model):
    """Orden estable: preferidos primero, luego contexto descendente, luego id."""
    model_id = model.get("id", "")
    for position, hint in enumerate(PREFERRED_HINTS):
        if model_id.startswith(hint) or model_id == hint:
            return (0, position, -int(model.get("context_length") or 0), model_id)
    return (1, 0, -int(model.get("context_length") or 0), model_id)


def fetch_catalog(api_key=None, timeout=30):
    """Descarga el catálogo completo de OpenRouter (público, no requiere clave)."""
    payload = _request("/models", api_key=None, timeout=timeout)
    models = payload.get("data") or []
    free = [m for m in models if _is_free(m) and _is_text_output(m)]
    free.sort(key=_rank)
    return {
        "fetched_at": time.time(),
        "total_models": len(models),
        "free_models": [
            {
                "id": m.get("id"),
                "name": m.get("name"),
                "context_length": m.get("context_length"),
                "modality": (m.get("architecture") or {}).get("modality"),
            }
            for m in free
        ],
    }


def catalog(repo_dir=".", refresh=False, ttl=CATALOG_TTL_SECONDS):
    """Devuelve el catálogo de modelos gratuitos, usando caché en disco."""
    path = os.path.join(repo_dir, CATALOG_FILE)
    cached = read_json(path, None)
    fresh = cached and (time.time() - float(cached.get("fetched_at") or 0)) < ttl
    if cached and fresh and not refresh:
        return cached
    try:
        payload = fetch_catalog()
    except ProviderError:
        if cached:
            cached["stale"] = True
            return cached
        raise
    atomic_write_json(path, payload)
    return payload


def free_model_ids(repo_dir=".", refresh=False):
    # El catálogo puede estar cacheado desde una versión anterior de las
    # preferencias. Reordenarlo en cada lectura aplica la política vigente
    # sin obligar a descargar el catálogo de nuevo.
    items = [item for item in catalog(repo_dir, refresh=refresh)["free_models"]
             if item.get("id")]
    items.sort(key=lambda item: _rank(item))
    return [item["id"] for item in items]


def choose_models(task="text", repo_dir=".", limit=3, refresh=False):
    """Lista ordenada de modelos gratuitos candidatos para una tarea."""
    ids = free_model_ids(repo_dir, refresh=refresh)
    if not ids:
        raise ProviderError("no hay modelos gratuitos en el catálogo")
    chosen = []
    for model_id in ids:
        if model_id not in chosen:
            chosen.append(model_id)
        if len(chosen) >= limit:
            break
    return chosen


# --------------------------------------------------------------------------
# Llamada de chat con rodeo de fallos
# --------------------------------------------------------------------------
def chat(messages, model, max_tokens=512, temperature=0.7, timeout=None):
    """Una llamada a un modelo concreto. Devuelve texto, uso y latencia."""
    api_key = _api_key()
    payload = {
        "model": model,
        "messages": messages,
        "max_tokens": int(max_tokens),
        "temperature": float(temperature),
    }
    started = time.time()
    data = _request("/chat/completions", payload=payload, api_key=api_key, timeout=timeout)
    latency = round((time.time() - started) * 1000, 1)
    choices = data.get("choices") or []
    if not choices:
        raise ProviderError("respuesta sin choices del modelo %s" % model)
    message = choices[0].get("message") or {}
    text = (message.get("content") or "").strip()
    if not text:
        raise ProviderError("respuesta vacía del modelo %s" % model)
    usage = data.get("usage") or {}
    return {
        "texto": text,
        "modelo": data.get("model") or model,
        "modo": "remote_openrouter",
        "provider": "openrouter",
        "usage": {
            "prompt_tokens": int(usage.get("prompt_tokens") or 0),
            "completion_tokens": int(usage.get("completion_tokens") or 0),
        },
        "latency_ms": latency,
        "coste_usd": 0.0,
    }


def chat_with_fallback(messages, models=None, task="text", repo_dir=".", max_tokens=768,
                       temperature=0.7, attempts_limit=5, retry_delay=1.2):
    """Prueba modelos gratuitos en orden hasta que uno responda.

    Devuelve el resultado con ``attempts`` que registra cada fallo. Si ninguno
    responde lanza ``ProviderError``: el motor decidirá degradar con el
    proveedor determinista y marcar ``degraded=True``.
    """
    candidates = list(models) if models else choose_models(task, repo_dir=repo_dir, limit=attempts_limit)
    attempts = []
    for model in candidates[:attempts_limit]:
        for retry in range(2):
            try:
                result = chat(messages, model, max_tokens=max_tokens, temperature=temperature)
            except ProviderError as error:
                detail = str(error)[:300]
                attempts.append({"model": model, "error": detail})
                if "429" in detail and retry == 0:
                    time.sleep(retry_delay * (retry + 1))
                    continue
                break
            result["attempts"] = attempts
            result["degraded"] = bool(attempts)
            return result
    raise ProviderError("ningún modelo gratuito respondió: %s" % attempts)


def health():
    """Estado de la cuenta sin revelar la clave."""
    try:
        data = _request("/key", api_key=_api_key(), timeout=20).get("data", {})
    except ProviderError as error:
        return {"ok": False, "error": str(error)[:200]}
    return {
        "ok": True,
        "is_free_tier": data.get("is_free_tier"),
        "limit": data.get("limit"),
        "usage": data.get("usage"),
        "limit_remaining": data.get("limit_remaining"),
    }


if __name__ == "__main__":  # pragma: no cover
    import sys

    if "--probe" in sys.argv:
        print(json.dumps(health(), indent=2, ensure_ascii=False))
    elif "--catalog" in sys.argv:
        data = catalog(".", refresh="--refresh" in sys.argv)
        print("total_models:", data.get("total_models"))
        print("free_models:", len(data.get("free_models", [])))
        for item in data.get("free_models", []):
            print(" ", item["id"], "| ctx", item.get("context_length"))
    else:
        print(__doc__)
