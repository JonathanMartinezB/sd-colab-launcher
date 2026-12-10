from __future__ import annotations

import json
import re
import shutil
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from .config import CIVITAI_TYPES, SHARED_SUBDIRS
from .util import register_secret, run, say

KINDS = tuple(SHARED_SUBDIRS)
_UA = "sd-colab-launcher"
_RE_API_DL = re.compile(r"civitai\.com/api/download/models/(\d+)")
_RE_VERSION_QS = re.compile(r"[?&]modelVersionId=(\d+)")
_RE_MODEL_PATH = re.compile(r"civitai\.com/models/(\d+)")


class DownloadError(RuntimeError):
    pass


@dataclass(frozen=True)
class Entry:
    kind: str | None   # None = autodetectar (solo Civitai)
    ref: str
    filename: str | None = None


def parse_entries(text: str) -> list[Entry]:
    """Una entrada por línea: [tipo::]referencia[|nombre.ext]. '#' comenta.

    referencia = URL de Civitai (página o api/download), número (ID de VERSIÓN de Civitai)
    o cualquier URL directa.
    """
    out: list[Entry] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        kind: str | None = None
        if "::" in line:
            head, rest = line.split("::", 1)
            if head.strip().lower() in KINDS:
                kind, line = head.strip().lower(), rest.strip()
        filename = None
        if "|" in line:
            line, filename = (p.strip() for p in line.rsplit("|", 1))
            filename = filename or None
        out.append(Entry(kind, line, filename))
    return out


def parse_civitai(ref: str) -> tuple[int | None, int | None]:
    """-> (version_id, model_id). Número suelto = ID de versión."""
    ref = ref.strip()
    if ref.isdigit():
        return int(ref), None
    m = _RE_API_DL.search(ref)
    if m:
        return int(m.group(1)), None
    if "civitai.com" in ref:
        v, mo = _RE_VERSION_QS.search(ref), _RE_MODEL_PATH.search(ref)
        return (int(v.group(1)) if v else None, int(mo.group(1)) if mo else None)
    return None, None


def is_civitai(ref: str) -> bool:
    return ref.strip().isdigit() or "civitai.com" in ref


def with_token(url: str, token: str) -> str:
    """Añade ?token= solo a URLs de civitai.com."""
    if not token:
        return url
    p = urllib.parse.urlsplit(url)
    if p.hostname not in ("civitai.com", "www.civitai.com"):
        return url
    q = urllib.parse.parse_qsl(p.query, keep_blank_values=True)
    q = [(k, v) for k, v in q if k != "token"] + [("token", token)]
    return urllib.parse.urlunsplit(p._replace(query=urllib.parse.urlencode(q)))


def classify(civitai_type: str | None) -> str | None:
    return CIVITAI_TYPES.get(civitai_type or "")


def _get_json(url: str, token: str) -> dict:
    headers = {"User-Agent": _UA}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as r:
            return json.load(r)
    except (urllib.error.URLError, ValueError, TimeoutError) as exc:
        raise DownloadError(f"API Civitai falló en {url}: {exc}") from exc


@dataclass(frozen=True)
class Resolved:
    url: str
    filename: str
    kind: str | None


def resolve_civitai(version_id: int | None, model_id: int | None, token: str) -> Resolved:
    if version_id is None:
        if model_id is None:
            raise DownloadError("URL de Civitai sin modelVersionId ni ID de modelo")
        versions = _get_json(f"https://civitai.com/api/v1/models/{model_id}", token).get("modelVersions") or []
        if not versions:
            raise DownloadError(f"El modelo {model_id} no tiene versiones")
        version_id = int(versions[0]["id"])  # la primera es la más reciente
    meta = _get_json(f"https://civitai.com/api/v1/model-versions/{version_id}", token)
    files = meta.get("files") or []
    if not files:
        raise DownloadError(f"La versión {version_id} no lista archivos")
    f = next((x for x in files if x.get("primary")), files[0])
    name, url = f.get("name"), f.get("downloadUrl")
    if not name or not url:
        raise DownloadError(f"Metadatos incompletos en la versión {version_id}")
    return Resolved(url, name, classify((meta.get("model") or {}).get("type")))


def _basename(url: str) -> str:
    return Path(urllib.parse.unquote(urllib.parse.urlsplit(url).path)).name


def fetch(url: str, dest_dir: Path, filename: str, token: str = "") -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    target = dest_dir / filename
    if target.is_file() and target.stat().st_size > 0 and not Path(f"{target}.aria2").exists():
        say(f"= ya existe: {target.name}")
        return target
    full = with_token(url, token)
    if shutil.which("aria2c"):
        run(["aria2c", "-c", "-x16", "-s16", "-k1M", "--console-log-level=error",
             "--summary-interval=0", "--auto-file-renaming=false", "--allow-overwrite=true",
             "-d", str(dest_dir), "-o", filename, full], quiet=True)
    else:
        run(["curl", "-fL", "--retry", "3", "-C", "-", "-o", str(target), full], quiet=True)
    if not target.is_file() or target.stat().st_size == 0:
        raise DownloadError(f"Descarga vacía o ausente: {filename}")
    say(f"+ {target.name} ({target.stat().st_size / 1e6:.1f} MB) -> {dest_dir}")
    return target


def download_entry(entry: Entry, shared: Path, token: str) -> Path:
    register_secret(token)
    if is_civitai(entry.ref):
        v, m = parse_civitai(entry.ref)
        res = resolve_civitai(v, m, token)
        kind = entry.kind or res.kind
        if kind is None:
            raise DownloadError(f"No sé dónde va {res.filename}; usa el prefijo tipo::  ({', '.join(KINDS)})")
        return fetch(res.url, shared / SHARED_SUBDIRS[kind], entry.filename or res.filename, token)
    name = entry.filename or _basename(entry.ref)
    if not name:
        raise DownloadError(f"No pude deducir el nombre de {entry.ref}; añade |nombre.ext")
    return fetch(entry.ref, shared / SHARED_SUBDIRS[entry.kind or "checkpoint"], name)
