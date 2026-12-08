"""ComunicaciÃ³n entre unidades de la colonia MICELIO (v3).

La colonia 001 no tenÃ­a canal entre esporas: cada unidad evolucionaba aislada.
AquÃ­ se aÃ±ade un bus persistente con tres mecanismos:

- **Mensajes dirigidos o broadcast** (alertas de energÃ­a, solicitudes de ayuda,
  ofertas de capacidad), con TTL y consumo por ciclo.
- **Herencia horizontal de capacidades**: una espora puede aprender una capacidad
  que otra comparte; la probabilidad depende de su exploraciÃ³n (plasticidad) y es
  determinista por semilla (hash de la espora + ciclo + mensaje).
- **Estigmergia (feromonas)**: canales de seÃ±al con depÃ³sito y decaimiento por
  ciclo; las esporas leen el canal de su casta y eso modula su contexto.

El registro es append-only (JSONL) y el estado de feromonas se guarda en JSON.
"""

import hashlib
import json
import os
import tempfile
from .persistence import replace_with_retry
from datetime import datetime, timezone


def _now():
    return datetime.now(timezone.utc).isoformat()


def _atomic_write_json(path, data):
    directory = os.path.dirname(path) or "."
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=directory, prefix=".comm-", suffix=".tmp", text=True)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        replace_with_retry(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


ROLE_CHANNELS = {
    "exploradora": "exploracion",
    "colonizadora": "expansion",
    "estabilizadora": "homeostasis",
    "arquitecta": "construccion",
    "analista": "memoria",
}


class MessageBus:
    """Bus de mensajes y feromonas de la colonia."""

    VERSION = "3.0"

    def __init__(self, memory_dir):
        self.memory_dir = memory_dir
        self.log_path = os.path.join(memory_dir, "communication.jsonl")
        self.state_path = os.path.join(memory_dir, "pheromones.json")
        self.state = self._load_state()

    # ------------------------------------------------------------ persistencia
    def _load_state(self):
        if os.path.exists(self.state_path):
            with open(self.state_path, "r", encoding="utf-8") as fh:
                state = json.load(fh)
        else:
            state = {}
        state.setdefault("version", self.VERSION)
        state.setdefault("cycle", 0)
        state.setdefault("channels", {})
        state.setdefault("totals", {"messages": 0, "capabilities_transferred": 0,
                                    "broadcasts": 0, "alerts": 0})
        return state

    def save(self):
        _atomic_write_json(self.state_path, self.state)

    def _append(self, record):
        os.makedirs(self.memory_dir, exist_ok=True)
        record.setdefault("ts", _now())
        record.setdefault("seq", int(self.state["totals"]["messages"]) + 1)
        with open(self.log_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        self.state["totals"]["messages"] += 1
        return record

    def history(self, limit=200):
        if not os.path.exists(self.log_path):
            return []
        records = []
        with open(self.log_path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
        return records[-limit:]

    # --------------------------------------------------------------- mensajes
    def send(self, sender, recipient, kind, payload, *, cycle=0, channel=None,
             ttl=3):
        record = self._append({
            "sender": sender,
            "recipient": recipient or "*",
            "kind": kind,
            "payload": payload or {},
            "channel": channel,
            "cycle": int(cycle),
            "ttl": int(ttl),
        })
        if kind == "alerta":
            self.state["totals"]["alerts"] += 1
        if recipient in (None, "*"):
            self.state["totals"]["broadcasts"] += 1
        return record

    def broadcast(self, sender, kind, payload, *, cycle=0, channel=None, ttl=3):
        return self.send(sender, "*", kind, payload, cycle=cycle, channel=channel, ttl=ttl)

    def inbox(self, recipient, cycle, include_broadcast=True):
        messages = []
        for record in self.history(limit=10000):
            if record.get("recipient") not in ((recipient,) + (("*",) if include_broadcast else ())):
                continue
            age = int(cycle) - int(record.get("cycle", 0))
            if age > int(record.get("ttl", 3)):
                continue
            messages.append(record)
        return messages

    # ------------------------------------------------------------- feromonas
    def deposit(self, channel, value, *, cycle=0, source="colonia"):
        channels = self.state["channels"]
        entry = channels.setdefault(channel, {"value": 0.0, "updated": cycle,
                                              "deposits": 0})
        entry["value"] = round(min(100.0, entry["value"] + float(value)), 4)
        entry["updated"] = int(cycle)
        entry["deposits"] += 1
        self.state["cycle"] = max(int(self.state.get("cycle", 0)), int(cycle))
        record = self._append({"sender": source, "recipient": "*", "kind": "feromona",
                               "payload": {"channel": channel, "value": value},
                               "channel": channel, "cycle": int(cycle), "ttl": 1})
        return record

    def read_channel(self, channel):
        entry = self.state["channels"].get(channel, {})
        return float(entry.get("value", 0.0) or 0.0)

    def decay(self, factor=0.85):
        for entry in self.state["channels"].values():
            entry["value"] = round(float(entry.get("value", 0.0)) * factor, 4)
        self.save()

    # --------------------------------------------------- transferencia horizontal
    @staticmethod
    def _transfer_roll(spore, cycle, message):
        payload = json.dumps({"spore": spore, "cycle": cycle,
                              "seq": message.get("seq"),
                              "sender": message.get("sender")},
                             sort_keys=True, ensure_ascii=False)
        return int(hashlib.sha256(payload.encode("utf-8")).hexdigest()[:8], 16) / 0xFFFFFFFF

    def deliver(self, spores, cycle):
        """Entrega mensajes, aplica transferencia horizontal y resume el ciclo.

        Devuelve un resumen con mensajes entregados, capacidades transferidas por
        unidad y seÃ±ales leÃ­das (estigmergia).
        """
        summary = {"cycle": int(cycle), "delivered": 0, "transferred": [],
                   "channels": {}, "alerts": 0}
        for spore in spores:
            sid = spore.get("spore_id")
            genome = spore.setdefault("genome", {})
            strategy = genome.get("estrategia", {}) or {}
            exploration = float(strategy.get("exploracion", 0.3) or 0.3)
            capabilities = genome.setdefault("capacidades", [])
            if not isinstance(capabilities, list):
                capabilities = list(capabilities or [])
                genome["capacidades"] = capabilities
            messages = [msg for msg in self.inbox(sid, cycle) if msg.get("sender") != sid]
            summary["delivered"] += len(messages)
            for message in messages:
                if message.get("kind") == "alerta":
                    summary["alerts"] += 1
                if message.get("kind") != "capacidad":
                    continue
                capability = message.get("payload", {}).get("capability")
                if not capability or capability in capabilities:
                    continue
                # La plasticidad (exploraciÃ³n) abre la puerta a la herencia horizontal.
                probability = min(0.9, max(0.05, exploration))
                if self._transfer_roll(sid, cycle, message) < probability:
                    capabilities.append(capability)
                    stored = genome.setdefault("memoria", {}).setdefault(
                        "capacidades_adquiridas", [])
                    if capability not in stored:
                        stored.append(capability)
                    self.state["totals"]["capabilities_transferred"] += 1
                    self._append({"sender": sid, "recipient": sid, "kind": "transferencia",
                                  "payload": {"capability": capability,
                                              "from": message.get("sender")},
                                  "channel": None, "cycle": int(cycle), "ttl": 0})
                    summary["transferred"].append({"unit": sid, "capability": capability,
                                                   "from": message.get("sender")})
            channel = ROLE_CHANNELS.get(spore.get("role") or "", "memoria")
            summary["channels"][channel] = round(self.read_channel(channel), 4)
        self.state["cycle"] = max(int(self.state.get("cycle", 0)), int(cycle))
        self.save()
        return summary


def broadcast_capabilities(bus, elites, cycle, population=None, limit=3):
    """Las Ã©lites comparten la capacidad **mÃ¡s rara** de su repertorio.

    Si existe `population`, se elige la capacidad con menor frecuencia en la
    colonia para maximizar la probabilidad de que el mensaje transfiera algo.
    """
    population = population or elites
    frequency = {}
    for spore in population:
        for capability in spore.get("genome", {}).get("capacidades", []) or []:
            frequency[capability] = frequency.get(capability, 0) + 1
    shared = 0
    for spore in elites[:limit]:
        genome = spore.get("genome", {})
        capabilities = list(genome.get("capacidades", []) or [])
        if not capabilities:
            continue
        capability = sorted(capabilities, key=lambda item: (frequency.get(item, 0), item))[0]
        bus.broadcast(spore.get("spore_id"), "capacidad",
                      {"capability": capability}, cycle=cycle, ttl=2)
        shared += 1
    return shared

