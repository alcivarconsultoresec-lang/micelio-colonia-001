"""Cliente seguro para conectar MICELIO con una instancia Freqtrade en dry-run.

La API de Freqtrade es el motor externo de ejecución y contabilidad. Este
adaptador nunca permite enviar órdenes si la instancia no declara dry_run=True.
"""

from __future__ import annotations

import base64
import json
import os
import urllib.error
import urllib.request


class FreqtradeError(RuntimeError):
    """Error de comunicación o respuesta de Freqtrade."""


class FreqtradeSafetyError(FreqtradeError):
    """La instancia remota no cumple las condiciones de simulación."""


class FreqtradeClient:
    def __init__(
        self,
        base_url: str | None = None,
        username: str | None = None,
        password: str | None = None,
        timeout: float = 8.0,
    ):
        self.base_url = (base_url or os.getenv(
            "MICELIO_FREQTRADE_URL", "http://127.0.0.1:8081"
        )).rstrip("/")
        self.username = username or os.getenv("MICELIO_FREQTRADE_USER", "")
        self.password = password or os.getenv("MICELIO_FREQTRADE_PASSWORD", "")
        self.timeout = timeout
        if not self.username or not self.password:
            raise ValueError(
                "Configura MICELIO_FREQTRADE_USER y MICELIO_FREQTRADE_PASSWORD."
            )

    def _request(self, path: str, method: str = "GET", payload=None):
        token = base64.b64encode(
            f"{self.username}:{self.password}".encode("utf-8")
        ).decode("ascii")
        body = None if payload is None else json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            self.base_url + "/api/v1" + path,
            data=body,
            method=method,
            headers={
                "Authorization": "Basic " + token,
                "Accept": "application/json",
                "Content-Type": "application/json",
                "User-Agent": "MICELIO-Freqtrade-Bridge/1.0",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = response.read().decode("utf-8")
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise FreqtradeError(
                f"Freqtrade respondió HTTP {exc.code}: {detail[:500]}"
            ) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise FreqtradeError(f"No se pudo conectar con Freqtrade: {exc}") from exc
        except json.JSONDecodeError as exc:
            raise FreqtradeError("Freqtrade devolvió una respuesta no JSON.") from exc

    def ping(self):
        return self._request("/ping")

    def config(self):
        return self._request("/show_config")

    def estado(self):
        config = self.config()
        return {
            "conectado": self.ping().get("status") == "pong",
            "plataforma": "Freqtrade",
            "version": config.get("version"),
            "exchange": config.get("exchange"),
            "modo": config.get("runmode"),
            "dry_run": config.get("dry_run"),
            "estado": config.get("state"),
            "pares": self._request("/whitelist").get("whitelist", []),
            "balance": self._request("/balance"),
            "posiciones": self._request("/status"),
            "rendimiento": self._request("/profit"),
        }

    def _exigir_simulacion(self):
        config = self.config()
        if config.get("dry_run") is not True or config.get("runmode") != "dry_run":
            raise FreqtradeSafetyError(
                "Operación bloqueada: MICELIO solo admite Freqtrade en dry-run."
            )
        if config.get("state") != "running":
            raise FreqtradeSafetyError(
                "Operación bloqueada: el motor Freqtrade no está RUNNING."
            )
        if not config.get("force_entry_enable"):
            raise FreqtradeSafetyError(
                "Operación bloqueada: force_entry_enable no está habilitado."
            )
        if config.get("trading_mode") == "spot" and config.get("short_allowed"):
            raise FreqtradeSafetyError(
                "Configuración spot inconsistente: short_allowed no puede ser true."
            )
        return config

    def abrir(self, pair: str, stake_amount: float, tag: str, side: str = "long"):
        config = self._exigir_simulacion()
        if side != "long":
            raise FreqtradeSafetyError(
                "Este puente spot solo admite posiciones LONG; no inventa cortos."
            )
        whitelist = self._request("/whitelist").get("whitelist", [])
        if pair not in whitelist:
            raise FreqtradeSafetyError(f"Par fuera de whitelist: {pair}")
        if stake_amount <= 0:
            raise ValueError("stake_amount debe ser positivo.")
        return self._request(
            "/forceenter",
            method="POST",
            payload={
                "pair": pair,
                "side": side,
                "stakeamount": float(stake_amount),
                "entry_tag": str(tag)[:100],
            },
        )

    def cerrar(self, trade_id: str | int):
        self._exigir_simulacion()
        return self._request(
            "/forceexit",
            method="POST",
            payload={"tradeid": str(trade_id)},
        )


if __name__ == "__main__":
    client = FreqtradeClient()
    print(json.dumps(client.estado(), ensure_ascii=False, indent=2))
