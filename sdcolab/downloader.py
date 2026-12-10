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
from .util import CommandError, brief, register_secret, run, say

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


def parse_entries(text: str, default_kind: str | None = None) -> list[Entry]:
    """Una entrada por línea: [tipo::]referencia[|nombre.ext]. '#' comenta.

    referencia = URL de Civitai (página o api/download), número (ID de VERSIÓN de Civitai)
    o cualquier URL directa.
    """
    out: list[Entry] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        kind: str | None = default_kind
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


def _is_civitai_url(url: str) -> bool:
    return urllib.parse.urlsplit(url).hostname in ("civitai.com", "www.civitai.com")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # noqa: D401
        return None


def probe(url: str, token: str) -> str:
    """Estado HTTP de la primera respuesta (sin seguir redirecciones), para diagnosticar."""
    headers = {"User-Agent": _UA}
    if token and _is_civitai_url(url):
        headers["Authorization"] = f"Bearer {token}"
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(urllib.request.Request(url, headers=headers), timeout=30) as r:
            code = r.status
    except urllib.error.HTTPError as e:
        code = e.code
    except (urllib.error.URLError, TimeoutError) as e:
        return f"sin respuesta ({e})"
    hints = {200: "ok", 301: "redirige (normal)", 302: "redirige (normal: key válida)", 307: "redirige (normal: key válida)",
             400: "petición rechazada", 401: "key ausente/inválida", 403: "requiere login, early access o contenido restringido",
             404: "no existe esa versión/archivo"}
    return f"HTTP {code} ({hints.get(code, 'inesperado')})"


def fetch(url: str, dest_dir: Path, filename: str, token: str = "") -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    target = dest_dir / filename
    control = Path(f"{target}.aria2")
    if target.is_file() and target.stat().st_size > 0 and not control.exists():
        say(f"= ya existe: {target.name}")
        return target
    attempts: list[tuple[str, list[str]]] = []
    if shutil.which("aria2c"):
        attempts.append(("aria2", ["aria2c", "-c", "-x16", "-s16", "-k1M", "--console-log-level=error",
                                   "--summary-interval=0", "--auto-file-renaming=false", "--allow-overwrite=true",
                                   "-d", str(dest_dir), "-o", filename, with_token(url, token)]))
    auth = ["-H", f"Authorization: Bearer {token}"] if token and _is_civitai_url(url) else []
    attempts.append(("curl", ["curl", "-fSL", "--retry", "3", *auth, "-o", str(target), url]))
    errors: list[str] = []
    for name, cmd in attempts:
        try:
            run(cmd, quiet=True)
            if target.is_file() and target.stat().st_size > 0:
                say(f"+ {target.name} ({target.stat().st_size / 1e6:.1f} MB) -> {dest_dir}")
                return target
            errors.append(f"{name}: descarga vacía")
        except CommandError as exc:
            errors.append(f"{name}: {brief(exc)}")
        target.unlink(missing_ok=True)  # no reanudar basura entre intentos
        control.unlink(missing_ok=True)
    raise DownloadError(f"{filename} -> " + " | ".join(errors) + f" | sondeo: {probe(url, token)}")


def download_entry(entry: Entry, shared: Path, token: str) -> Path:
    register_secret(token)
    if is_civitai(entry.ref):
        v, m = parse_civitai(entry.ref)
        res = resolve_civitai(v, m, token)
        kind = entry.kind or res.kind
        if entry.kind and res.kind and entry.kind != res.kind:
            say(f"! Civitai dice que {res.filename} es '{res.kind}' pero está en la lista '{entry.kind}'; respeto tu lista.")
        if kind is None:
            raise DownloadError(f"No sé dónde va {res.filename}; usa el prefijo tipo::  ({', '.join(KINDS)})")
        return fetch(res.url, shared / SHARED_SUBDIRS[kind], entry.filename or res.filename, token)
    name = entry.filename or _basename(entry.ref)
    if not name:
        raise DownloadError(f"No pude deducir el nombre de {entry.ref}; añade |nombre.ext")
    return fetch(entry.ref, shared / SHARED_SUBDIRS[entry.kind or "checkpoint"], name)
