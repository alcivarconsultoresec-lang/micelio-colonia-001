"""Renderiza secretos locales en la configuración Freqtrade sin versionarlos."""
import json
import os
from pathlib import Path

root = Path("/freqtrade/user_data")
source = json.loads((root / "config.json").read_text(encoding="utf-8"))
password = os.environ.get("FT_API_PASSWORD", "")
jwt = os.environ.get("FT_JWT_SECRET", "")
if len(password) < 24 or len(jwt) < 24:
    raise SystemExit("FT_API_PASSWORD y FT_JWT_SECRET deben tener al menos 24 caracteres.")
def replace(value):
    if isinstance(value, dict):
        return {k: replace(v) for k, v in value.items()}
    if isinstance(value, list):
        return [replace(v) for v in value]
    if value == "${FT_API_PASSWORD}":
        return password
    if value == "${FT_JWT_SECRET}":
        return jwt
    return value
config = replace(source)
if config.get("dry_run") is not True or config.get("force_entry_enable") is not True:
    raise SystemExit("Configuración insegura: se exige dry_run y force_entry_enable.")
(root / "config.runtime.json").write_text(
    json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8"
)
print("Configuración Freqtrade local renderizada; secretos no se imprimen.")
