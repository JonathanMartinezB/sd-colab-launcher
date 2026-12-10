from __future__ import annotations

import getpass
import json
import os
from pathlib import Path

from .util import register_secret, say


def _store() -> Path:
    base = Path("/content") if Path("/content").is_dir() else Path.home()
    return base / ".sdcolab_keys.json"


def _load() -> dict[str, str]:
    try:
        data = json.loads(_store().read_text(encoding="utf-8"))
        return {k: v for k, v in data.items() if isinstance(v, str)}
    except (OSError, ValueError):
        return {}


def _save(data: dict[str, str]) -> None:
    fd = os.open(_store(), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(data, fh)


def _from_colab_secrets(name: str) -> str:
    try:
        from google.colab import userdata  # type: ignore
        return (userdata.get(name) or "").strip()
    except Exception:  # no es Colab, sin secreto, o sin permiso de acceso
        return ""


def set_keys(civitai: str = "", zrok: str = "") -> None:
    """Guarda las keys escritas en la celda de keys (variable de entorno + archivo 0600)."""
    data = _load()
    for name, val in (("CIVITAI_API_KEY", civitai.strip()), ("ZROK_TOKEN", zrok.strip())):
        if val:
            data[name] = val
            os.environ[name] = val
            register_secret(val)
    _save(data)
    for name in ("CIVITAI_API_KEY", "ZROK_TOKEN"):
        state = "OK" if (os.environ.get(name) or _from_colab_secrets(name) or data.get(name)) else "falta"
        say(f"  {name}: {state}")


def get_key(name: str, prompt: str, *, required: bool, ask: bool = True) -> str:
    """Orden: variable de entorno -> Secretos de Colab -> archivo local -> (opcional) prompt oculto."""
    value = os.environ.get(name, "").strip() or _from_colab_secrets(name) or _load().get(name, "")
    if not value and ask:
        suffix = "" if required else " (Enter para omitir)"
        value = getpass.getpass(f"{prompt}{suffix}: ").strip()
        if value:
            data = _load()
            data[name] = value
            _save(data)
    if not value and required:
        raise SystemExit(f"Falta {name}. Pégala en la celda de keys (celda 2).")
    register_secret(value)
    return value


def forget_keys() -> None:
    for name in ("CIVITAI_API_KEY", "ZROK_TOKEN"):
        os.environ.pop(name, None)
    try:
        _store().unlink()
        say("Keys guardadas borradas.")
    except FileNotFoundError:
        say("No había keys guardadas.")
