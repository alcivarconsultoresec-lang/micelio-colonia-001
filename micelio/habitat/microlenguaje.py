"""Microlenguaje determinista y transferible para colonias MICELIO.

La gramática es dato, no código: cada regla referencia un operador cerrado
del intérprete. No se usa eval/exec, imports dinámicos ni ejecución arbitraria.
"""

from __future__ import annotations

import hashlib
import json
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP


SCHEMA_VERSION = 1
MAX_RULES = 64
MAX_STEPS = 128
MAX_PATH_DEPTH = 8

_OPERATORS = {
    "get": {"required": {"path"}},
    "number": {"required": set()},
    "multiply": {"required": {"value"}},
    "add": {"required": {"value"}},
    "round": {"required": {"digits"}},
}


class ErrorMicrolenguaje(ValueError):
    """Paquete, gramática o programa inválido."""


def _canonico(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"),
        ensure_ascii=False, allow_nan=False,
    )


def _decimal(value):
    if isinstance(value, bool) or value is None:
        raise ErrorMicrolenguaje("se esperaba un valor numérico")
    try:
        return Decimal(str(value).replace(",", "."))
    except (InvalidOperation, ValueError):
        raise ErrorMicrolenguaje("valor numérico inválido") from None


def _salida(value):
    if not value.is_finite():
        raise ErrorMicrolenguaje("resultado numérico no finito")
    if value == value.to_integral_value():
        return int(value)
    return float(value)


class Microlenguaje:
    """Carga, valida y ejecuta un lenguaje recibido como paquete JSON.

    Formato:
      {
        "schema_version": 1,
        "language_id": "nombre",
        "version": 1,
        "rules": {"alias": {"opcode": "get"}},
        "program": [{"rule": "alias", "args": {"path": "campo"}}]
      }

    Los alias y la secuencia de reglas pueden ser nuevos para la colonia
    receptora. El significado ejecutable queda limitado al conjunto de
    operadores deterministas de este intérprete.
    """

    def __init__(self, package):
        if not isinstance(package, dict):
            raise ErrorMicrolenguaje("el paquete debe ser un objeto")
        if package.get("schema_version") != SCHEMA_VERSION:
            raise ErrorMicrolenguaje("versión de esquema no compatible")

        language_id = package.get("language_id")
        version = package.get("version")
        rules = package.get("rules")
        program = package.get("program")

        if not isinstance(language_id, str) or not language_id.strip():
            raise ErrorMicrolenguaje("language_id obligatorio")
        if not isinstance(version, int) or isinstance(version, bool) or version < 1:
            raise ErrorMicrolenguaje("versión de lenguaje inválida")
        if not isinstance(rules, dict) or not 1 <= len(rules) <= MAX_RULES:
            raise ErrorMicrolenguaje("cantidad de reglas inválida")
        if not isinstance(program, list) or not 1 <= len(program) <= MAX_STEPS:
            raise ErrorMicrolenguaje("cantidad de pasos inválida")

        self.package = {
            "schema_version": SCHEMA_VERSION,
            "language_id": language_id,
            "version": version,
            "rules": rules,
            "program": program,
        }
        self._validate()
        self.fingerprint = hashlib.sha256(
            _canonico(self.package).encode("utf-8")
        ).hexdigest()
        expected_fingerprint = package.get("fingerprint")
        if (expected_fingerprint is not None
                and expected_fingerprint != self.fingerprint):
            raise ErrorMicrolenguaje("huella del paquete no coincide")

    @classmethod
    def cargar(cls, payload):
        """Importa un paquete JSON o un objeto ya decodificado."""
        if isinstance(payload, str):
            try:
                payload = json.loads(payload)
            except json.JSONDecodeError as exc:
                raise ErrorMicrolenguaje("JSON inválido") from exc
        return cls(payload)

    def _validate(self):
        for rule_id, rule in self.package["rules"].items():
            if not isinstance(rule_id, str) or not rule_id.strip():
                raise ErrorMicrolenguaje("identificador de regla inválido")
            if not isinstance(rule, dict) or set(rule) != {"opcode"}:
                raise ErrorMicrolenguaje("cada regla debe declarar solo opcode")
            if rule["opcode"] not in _OPERATORS:
                raise ErrorMicrolenguaje("operador no permitido: %s" % rule["opcode"])

        for step in self.package["program"]:
            if not isinstance(step, dict) or set(step) != {"rule", "args"}:
                raise ErrorMicrolenguaje("paso de programa mal formado")
            rule_id = step["rule"]
            if rule_id not in self.package["rules"]:
                raise ErrorMicrolenguaje("regla no declarada: %s" % rule_id)
            args = step["args"]
            if not isinstance(args, dict):
                raise ErrorMicrolenguaje("args debe ser un objeto")
            opcode = self.package["rules"][rule_id]["opcode"]
            required = _OPERATORS[opcode]["required"]
            if set(args) != required:
                raise ErrorMicrolenguaje(
                    "argumentos incorrectos para %s: esperados %s"
                    % (opcode, sorted(required))
                )
            if opcode == "get":
                path = args["path"]
                parts = path.split(".") if isinstance(path, str) else path
                if (not isinstance(parts, list) or not parts
                        or len(parts) > MAX_PATH_DEPTH
                        or any(not isinstance(p, str) or not p for p in parts)):
                    raise ErrorMicrolenguaje("ruta de campo inválida")
            if opcode == "round":
                digits = args["digits"]
                if (not isinstance(digits, int) or isinstance(digits, bool)
                        or not 0 <= digits <= 8):
                    raise ErrorMicrolenguaje("digits debe estar entre 0 y 8")
            if opcode in {"multiply", "add"}:
                _decimal(args["value"])

    def exportar(self):
        """Devuelve una copia JSON del paquete más su huella verificable."""
        result = json.loads(_canonico(self.package))
        result["fingerprint"] = self.fingerprint
        return result

    def ejecutar(self, context):
        """Ejecuta el programa sobre un contexto nuevo sin modificarlo."""
        if not isinstance(context, dict):
            raise ErrorMicrolenguaje("el contexto debe ser un objeto")
        value = context
        for step in self.package["program"]:
            rule = self.package["rules"][step["rule"]]
            opcode = rule["opcode"]
            args = step["args"]

            if opcode == "get":
                path = args["path"]
                parts = path.split(".") if isinstance(path, str) else path
                value = self._get_path(value, parts)
            elif opcode == "number":
                value = _decimal(value)
            elif opcode == "multiply":
                value = _decimal(value) * _decimal(args["value"])
            elif opcode == "add":
                value = _decimal(value) + _decimal(args["value"])
            elif opcode == "round":
                quantum = Decimal("1").scaleb(-args["digits"])
                value = _decimal(value).quantize(quantum, rounding=ROUND_HALF_UP)

        if isinstance(value, Decimal):
            return _salida(value)
        return value

    @staticmethod
    def _get_path(value, parts):
        for part in parts:
            if not isinstance(value, dict) or part not in value:
                raise ErrorMicrolenguaje("campo no encontrado: %s" % part)
            value = value[part]
        return value
