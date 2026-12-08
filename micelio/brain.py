"""Cerebro de MICELIO: cadena de proveedores intercambiables (v4).

Dos piezas:

* ``OfflineBrain``: heurística local determinista. No usa red, no cuesta dinero y
  produce una salida accionable a partir del genoma. Es el proveedor de último
  recurso y, sobre todo, el **control negativo** del sistema: si la colonia no
  mejora ni con este cerebro, el problema no es el modelo.
* ``HybridBrain``: intenta en orden los proveedores configurados (Ollama local,
  endpoint compatible con OpenAI, determinista) y **declara** lo que ocurre. Si
  un proveedor falla, queda en ``attempts``; si todos fallan, el resultado se
  marca ``degraded=True``. En modo ``strict`` se lanza ``ProviderError`` en vez
  de degradar en silencio.

Diferencia con la v3: el fitness ya no depende del modo del proveedor (eso era
el defecto C-01 del proyecto original). Aquí el proveedor solo produce el texto;
la puntuación la decide el evaluador sobre tareas con semilla fija.

Autoría: recuperado de ``micelio-colonia-001`` (OfflineBrain es nuevo de la v3) y
modernizado para la misión de resurrección.
"""

import hashlib
import json

from .providers import DeterministicProvider, ProviderError, build_chain


class OfflineBrain:
    """Genera la respuesta del ciclo con heurísticas deterministas y medibles."""

    name = "offline"
    model = "micelio-heuristic-v1"

    def generate(self, prompt, genoma):
        strategy = genoma.get("estrategia", {}) or {}
        temperature = float(strategy.get("temperatura", 0.7) or 0.7)
        exploration = float(strategy.get("exploracion", 0.3) or 0.3)
        mutation = float(strategy.get("tasa_mutacion", 0.1) or 0.1)
        capabilities = ", ".join(genoma.get("capacidades", []) or ["generar_respuesta"])
        digest = hashlib.sha256(
            json.dumps({"prompt": prompt, "genoma": genoma}, sort_keys=True,
                       ensure_ascii=False).encode("utf-8")).hexdigest()[:12]

        texto = (
            "Diagnóstico: la colonia está en generación {gen} con objetivo "
            "«{objetivo}» y capacidades [{caps}]. Temperatura {temp:.2f}, "
            "exploración {expl:.2f}, mutación {mut:.2f}. Acción recomendada: "
            "explotar el linaje dominante y reservar una rama de exploración con "
            "probabilidad {expl:.2f}. Siguiente mutación útil: {accion_expl} "
            "exploración hacia 0.30 y {accion_mut} plasticidad hacia 0.30. "
            "Huella de ejecución {digest}."
        ).format(
            gen=genoma.get("generacion", 1),
            objetivo=genoma.get("objetivo", "general"),
            caps=capabilities,
            temp=temperature,
            expl=exploration,
            mut=mutation,
            accion_expl="aumentar" if exploration < 0.35 else "reducir",
            accion_mut="aumentar" if mutation < 0.25 else "reducir",
            digest=digest,
        )
        prompt_tokens = max(1, len(prompt) // 4)
        completion_tokens = max(1, len(texto) // 4)
        return {
            "texto": texto,
            "fitness": 0.0,  # lo fija el evaluador, no el proveedor
            "modo": "local_fallback_v4",
            "modelo": self.model,
            "provider": self.name,
            "usage": {"prompt_tokens": prompt_tokens,
                      "completion_tokens": completion_tokens,
                      "total_tokens": prompt_tokens + completion_tokens},
        }


class HybridBrain:
    """Cadena de proveedores intercambiables con degradación explícita.

    Contrato de fallo: si ningún proveedor responde se usa el determinista y el
    resultado queda marcado ``degraded=True`` con la lista ``attempts``. Nunca se
    oculta el fallo; en modo ``strict`` se lanza ``ProviderError``.
    """

    def __init__(self, repo_dir=None, prefer_local_ai=False, preferred=None,
                 allow_network=None, strict=False):
        self.repo_dir = repo_dir
        self.prefer_local_ai = prefer_local_ai
        self.strict = strict
        self.offline = OfflineBrain()
        self.errors = []
        try:
            self.chain = build_chain(preferred=preferred,
                                     allow_network=allow_network,
                                     prefer_network=prefer_local_ai)
        except Exception as error:  # proveedor mal configurado: se registra
            self.errors.append({"provider": "chain", "error": str(error)})
            self.chain = [DeterministicProvider()]
        self.last_provider = None
        self.degraded = False

    def providers(self):
        """Nombres de la cadena activa, en orden de intento."""
        return [provider.name for provider in self.chain]

    def generate(self, prompt, genoma):
        attempts = []
        for provider in self.chain:
            try:
                result = provider.generate(prompt, genoma)
            except Exception as error:  # noqa: BLE001 - se registra y se sigue
                attempts.append({"provider": provider.name, "error": str(error)})
                self.errors.append(attempts[-1])
                continue
            result.setdefault("provider", provider.name)
            result["attempts"] = attempts
            result["degraded"] = bool(attempts)
            self.last_provider = provider.name
            self.degraded = bool(attempts)
            return result

        if self.strict:
            raise ProviderError("ningún proveedor respondió: %s" % attempts)

        result = self.offline.generate(prompt, genoma)
        result["provider"] = "deterministic"
        result["modo"] = "local_fallback_v4"
        result["attempts"] = attempts
        result["degraded"] = True
        result["errores_proveedores"] = list(attempts) + list(self.errors)
        self.last_provider = "deterministic"
        self.degraded = True
        return result
