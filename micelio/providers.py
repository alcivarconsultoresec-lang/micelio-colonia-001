"""Proveedores de IA intercambiables para MICELIO (v4).

Objetivo de ingeniería: la inteligencia del ecosistema no puede ser un punto
único de fallo ni depender de un proveedor concreto. Aquí se define un contrato
mínimo (``Provider``) y un registro de implementaciones que el motor puede
intercambiar sin tocar la colonia.

Reglas económicas y de seguridad implementadas:

* **Coste cero por defecto.** La cadena por defecto solo incluye el proveedor
  determinista local: no abre sockets, no gasta cuota y funciona sin red.
* **Sin llamadas no autorizadas.** Los proveedores de red (Ollama local y
  cualquier endpoint compatible con OpenAI) solo se activan si el usuario los
  habilita explícitamente con ``MICELIO_ALLOW_NETWORK=1`` o
  ``--prefer-local-ai``. Además se sondean antes de usarlos.
* **Sin secretos en el código.** Las claves se leen de variables de entorno y
  nunca se escriben en logs ni en el estado de la colonia.
* **Fallos explícitos.** Un proveedor que falla se registra en ``attempts`` y el
  resultado se marca ``degraded=True``. No se silencia el fallo.

Uso:
    python -m micelio.providers --probe
"""

import json
import os
import socket
import urllib.error
import urllib.request

DEFAULT_OLLAMA_URL = os.getenv("MICELIO_OLLAMA_URL", "http://127.0.0.1:11434")
DEFAULT_LOCAL_OPENAI_URL = os.getenv("MICELIO_OPENAI_LOCAL_URL", "http://127.0.0.1:5001/v1")
DEFAULT_TIMEOUT = float(os.getenv("MICELIO_PROVIDER_TIMEOUT", "60"))


class ProviderError(RuntimeError):
    """Fallo de un proveedor: se propaga, no se silencia."""


class Provider:
    """Contrato mínimo de un proveedor de inteligencia."""

    name = "abstract"
    model = ""
    cost_per_1k_tokens = 0.0
    requires_network = False

    def available(self):
        """Devuelve (bool, motivo)."""
        return False, "proveedor abstracto"

    def generate(self, prompt, genome):
        """Devuelve un dict con al menos: texto, modo, modelo, provider, usage."""
        raise NotImplementedError


# --------------------------------------------------------------------------
# 1. Determinista local (siempre disponible, coste 0)
# --------------------------------------------------------------------------
class DeterministicProvider(Provider):
    """Heurística local. No usa red ni modelos externos; coste 0."""

    name = "deterministic"
    model = "micelio-heuristic-v1"
    cost_per_1k_tokens = 0.0
    requires_network = False

    def available(self):
        return True, "local, sin red"

    def generate(self, prompt, genome):
        # Import diferido para evitar el ciclo brain <-> providers.
        from .brain import OfflineBrain

        result = OfflineBrain().generate(prompt, genome)
        result["brain"] = "offline"
        result["provider"] = self.name  # identifica el proveedor real de la cadena
        return result


# --------------------------------------------------------------------------
# 2. Ollama local (red loopback, gratuito)
# --------------------------------------------------------------------------
class OllamaProvider(Provider):
    """Modelos abiertos servidos por Ollama en la propia máquina."""

    name = "ollama"
    requires_network = True
    cost_per_1k_tokens = 0.0

    def __init__(self, model=None, base_url=None):
        self.model = model or os.getenv("MICELIO_OLLAMA_MODEL", "llama3.2:3b")
        self.base_url = (base_url or DEFAULT_OLLAMA_URL).rstrip("/")

    def available(self):
        host, port = _split_host_port(self.base_url, 11434)
        if not _port_open(host, port, timeout=0.3):
            return False, "puerto %s:%s cerrado (Ollama no está corriendo)" % (host, port)
        try:
            with urllib.request.urlopen(self.base_url + "/api/tags", timeout=2) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except Exception as error:  # noqa: BLE001 - se reporta el motivo
            return False, "sin respuesta de /api/tags: %s" % error
        models = [item.get("name", "") for item in payload.get("models", [])]
        if not models:
            return False, "Ollama responde pero no tiene modelos descargados"
        if self.model not in models:
            return True, "disponible; modelo %r no listado (se usará el primero)" % self.model
        return True, "disponible con %s" % self.model

    def generate(self, prompt, genome):
        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": float((genome.get("estrategia") or {}).get("temperatura", 0.7)),
            },
        }
        request = urllib.request.Request(
            self.base_url + "/api/generate",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=DEFAULT_TIMEOUT) as response:
                data = json.loads(response.read().decode("utf-8"))
        except Exception as error:  # noqa: BLE001
            raise ProviderError("ollama: %s" % error)
        return {
            "texto": (data.get("response") or "").strip(),
            "fitness": 0.0,
            "modo": "remote_ollama",
            "modelo": data.get("model") or self.model,
            "provider": self.name,
            "usage": {
                "prompt_tokens": int(data.get("prompt_eval_count") or 0),
                "completion_tokens": int(data.get("eval_count") or 0),
            },
        }


# --------------------------------------------------------------------------
# 3. OpenRouter (solo modelos gratuitos, opt-in)
# --------------------------------------------------------------------------
class OpenRouterProvider(Provider):
    """Modelos gratuitos de OpenRouter con rodeo entre modelos.

    Nunca usa rutas de pago: el cliente ``openrouter`` filtra por precio 0.
    """

    name = "openrouter"
    model = "auto-free"
    requires_network = True
    cost_per_1k_tokens = 0.0

    def available(self):
        if not os.getenv("OPENROUTER_API_KEY", "").strip():
            return False, "OPENROUTER_API_KEY no definida"
        try:
            from . import openrouter as client

            catalog = client.catalog(repo_dir=self._repo_dir or ".")
        except Exception as error:  # noqa: BLE001
            return False, "catálogo no disponible: %s" % str(error)[:160]
        free = catalog.get("free_models") or []
        if not free:
            return False, "sin modelos gratuitos en el catálogo"
        self.model = free[0].get("id") or self.model
        return True, "%d modelos gratuitos; preferido %s" % (len(free), self.model)

    def __init__(self, repo_dir="."):
        self._repo_dir = repo_dir

    def generate(self, prompt, genome):
        from . import openrouter as client

        strategy = genome.get("estrategia") or {}
        try:
            result = client.chat_with_fallback(
                [{"role": "user", "content": prompt}],
                task="text",
                repo_dir=self._repo_dir or ".",
                max_tokens=int(strategy.get("max_tokens", 700) or 700),
                temperature=float(strategy.get("temperatura", 0.7) or 0.7),
                attempts_limit=5,
            )
        except client.ProviderError as error:
            raise ProviderError(str(error))
        return {
            "texto": result["texto"],
            "fitness": 0.0,
            "modo": "remote_openrouter",
            "modelo": result.get("modelo") or self.model,
            "provider": self.name,
            "usage": result.get("usage") or {},
            "latency_ms": result.get("latency_ms"),
            "coste_usd": 0.0,
            "attempts": result.get("attempts") or [],
        }


# --------------------------------------------------------------------------
# 4. Endpoint compatible con OpenAI (opt-in, puede tener coste)
# --------------------------------------------------------------------------
class OpenAICompatibleProvider(Provider):
    """Cualquier API compatible con OpenAI (local o remota).

    Solo se activa si ``MICELIO_OPENAI_URL`` está definida y la red está
    autorizada. Nunca se envía la clave a logs ni al estado.
    """

    name = "openai_compatible"
    requires_network = True

    def __init__(self, base_url=None, model=None, api_key=None):
        self.base_url = (base_url or os.getenv("MICELIO_OPENAI_URL") or "").rstrip("/")
        self.model = model or os.getenv("MICELIO_OPENAI_MODEL", "gpt-4o-mini")
        self.api_key = api_key or os.getenv("MICELIO_OPENAI_KEY", "")

    def available(self):
        if not self.base_url:
            return False, "MICELIO_OPENAI_URL no definida"
        host, port = _split_host_port(self.base_url, 443)
        if not _port_open(host, port, timeout=0.5):
            return False, "endpoint inalcanzable (%s:%s)" % (host, port)
        return True, "endpoint configurado: %s" % self.base_url

    def generate(self, prompt, genome):
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": float((genome.get("estrategia") or {}).get("temperatura", 0.7)),
        }
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = "Bearer " + self.api_key
        request = urllib.request.Request(
            self.base_url + "/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=DEFAULT_TIMEOUT) as response:
                data = json.loads(response.read().decode("utf-8"))
        except Exception as error:  # noqa: BLE001
            raise ProviderError("openai_compatible: %s" % error)
        try:
            texto = data["choices"][0]["message"]["content"].strip()
        except (KeyError, IndexError, TypeError) as error:
            raise ProviderError("respuesta inesperada del endpoint: %s" % error)
        usage = data.get("usage") or {}
        return {
            "texto": texto,
            "fitness": 0.0,
            "modo": "remote_openai_compatible",
            "modelo": data.get("model") or self.model,
            "provider": self.name,
            "usage": {
                "prompt_tokens": int(usage.get("prompt_tokens") or 0),
                "completion_tokens": int(usage.get("completion_tokens") or 0),
            },
        }


# --------------------------------------------------------------------------
# Utilidades
# --------------------------------------------------------------------------
def _split_host_port(url, default_port):
    rest = url.split("://", 1)[-1].split("/", 1)[0]
    if ":" in rest:
        host, port = rest.rsplit(":", 1)
        try:
            return host, int(port)
        except ValueError:
            return host, default_port
    return rest, default_port


def _port_open(host, port, timeout=0.3):
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def network_allowed(explicit=None):
    """La red solo se usa con autorización explícita."""
    if explicit is not None:
        return bool(explicit)
    return os.getenv("MICELIO_ALLOW_NETWORK", "0") == "1"


def registry():
    """Catálogo de proveedores disponibles en este despliegue."""
    return {
        "deterministic": DeterministicProvider,
        "openrouter": OpenRouterProvider,
        "ollama": OllamaProvider,
        "openai_compatible": OpenAICompatibleProvider,
    }


def probe_all(allow_network=None):
    """Sonadea cada proveedor sin generar texto. Devuelve informe serializable."""
    allow = network_allowed(allow_network)
    report = []
    for name, factory in registry().items():
        try:
            provider = factory()
        except Exception as error:  # noqa: BLE001
            report.append({"provider": name, "available": False, "reason": "init: %s" % error})
            continue
        if provider.requires_network and not allow:
            report.append({
                "provider": name,
                "available": False,
                "reason": "red no autorizada (MICELIO_ALLOW_NETWORK=0)",
                "requires_network": True,
            })
            continue
        try:
            available, reason = provider.available()
        except Exception as error:  # noqa: BLE001
            available, reason = False, "probe: %s" % error
        report.append({
            "provider": name,
            "model": getattr(provider, "model", ""),
            "available": bool(available),
            "reason": reason,
            "requires_network": provider.requires_network,
            "cost_per_1k_tokens": provider.cost_per_1k_tokens,
        })
    return report


def build_chain(preferred=None, allow_network=None, prefer_network=False):
    """Construye la cadena de proveedores ordenada por preferencia y disponibilidad.

    El proveedor determinista va siempre al final como red de seguridad
    declarada: si todo lo demás falla, el ciclo se marca ``degraded``.
    """
    allow = network_allowed(allow_network)
    chain = []
    if preferred:
        factory = registry().get(preferred)
        if factory is None:
            raise ProviderError("proveedor desconocido: %r" % preferred)
        chain.append(factory())
    if prefer_network and allow:
        for name in ("openrouter", "ollama", "openai_compatible"):
            if preferred and name == preferred:
                continue
            chain.append(registry()[name]())
    chain.append(DeterministicProvider())
    # Sondeo real solo de los proveedores de red ya construidos.
    usable = []
    for provider in chain:
        if provider.requires_network:
            available, reason = provider.available()
            if not available:
                provider._unavailable_reason = reason
                provider._is_available = False
                continue
        usable.append(provider)
    return usable


if __name__ == "__main__":  # pragma: no cover
    import sys

    if "--probe" in sys.argv:
        print(json.dumps(probe_all(), indent=2, ensure_ascii=False))
    else:
        print(__doc__)
