from __future__ import annotations

import json
import re
import shutil
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from .config import CIVITAI_TYPES, SHARED_SUBDIRS
from .util import CommandError, brief, register_secret, run, say

KINDS = tuple(SHARED_SUBDIRS)
_UA = "sd-colab-launcher"
CIVITAI_HOSTS = ("civitai.com", "www.civitai.com", "civitai.red", "www.civitai.red",
                 "civitai.green", "www.civitai.green")
_API_HOSTS = ("civitai.com", "civitai.red")  # orden de prueba para la API y las descargas
_RE_API_DL = re.compile(r"civitai\.(?:com|red|green)/api/download/models/(\d+)")
_RE_VERSION_QS = re.compile(r"[?&]modelVersionId=(\d+)")
_RE_MODEL_PATH = re.compile(r"civitai\.(?:com|red|green)/models/(\d+)")


def _host(ref: str) -> str:
    ref = ref.strip()
    return (urllib.parse.urlsplit(ref if "://" in ref else f"https://{ref}").hostname or "").lower()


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
    if _host(ref) in CIVITAI_HOSTS:
        v, mo = _RE_VERSION_QS.search(ref), _RE_MODEL_PATH.search(ref)
        return (int(v.group(1)) if v else None, int(mo.group(1)) if mo else None)
    return None, None


def is_civitai(ref: str) -> bool:
    return ref.strip().isdigit() or _host(ref) in CIVITAI_HOSTS


def with_token(url: str, token: str) -> str:
    """Añade ?token= solo a URLs de civitai.com."""
    if not token:
        return url
    p = urllib.parse.urlsplit(url)
    if p.hostname not in CIVITAI_HOSTS:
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
    fmt: str | None = None       # metadata.format de Civitai: SafeTensor / PickleTensor
    size_kb: float | None = None


MODEL_EXTS = (".safetensors", ".ckpt", ".pt", ".pth", ".bin", ".sft", ".gguf", ".onnx")


def with_extension(name: str, fmt: str | None, kind: str | None) -> str:
    """Si el nombre no trae extensión de modelo, la deduce del formato que declara Civitai."""
    if name.lower().endswith(MODEL_EXTS):
        return name
    f = (fmt or "").lower()
    if f == "safetensor":
        return f"{name}.safetensors"
    if f == "pickletensor":
        return f"{name}.ckpt" if kind == "checkpoint" else f"{name}.pt"
    return name


def validate_download(path: Path, expected_kb: float | None = None) -> str | None:
    """None si el archivo parece un modelo válido; si no, el motivo (HTML de login, truncado...)."""
    try:
        size = path.stat().st_size
        with open(path, "rb") as fh:
            head = fh.read(64)
    except OSError as exc:
        return f"no se puede leer: {exc}"
    if size == 0:
        return "archivo vacío"
    stripped = head.lstrip()
    if stripped[:1] == b"<" or stripped[:8].lower() == b'{"error':
        return f"contiene HTML/JSON de error, no un modelo (empieza por {stripped[:30]!r}): login, permisos o key inválida"
    ext = path.suffix.lower()
    if ext in (".safetensors", ".sft"):
        n = int.from_bytes(head[:8], "little")
        if not (0 < n < 200_000_000 and head[8:9] == b"{" and size >= 8 + n):
            return "cabecera safetensors inválida o archivo incompleto"
    elif ext in (".ckpt", ".pt", ".pth", ".bin") and not (head[:2] == b"PK" or head[:1] == b"\x80"):
        return "no parece un archivo de modelo (ni zip ni pickle)"
    if expected_kb and size < expected_kb * 1024 * 0.98:
        return f"incompleto: {size / 1e6:.1f} MB de {expected_kb * 1024 / 1e6:.1f} MB esperados"
    return None


def _api_json(path: str, token: str, hosts: tuple[str, ...]) -> dict:
    last: DownloadError | None = None
    for h in hosts:
        try:
            return _get_json(f"https://{h}{path}", token)
        except DownloadError as exc:
            last = exc
    assert last is not None
    raise last


def resolve_civitai(version_id: int | None, model_id: int | None, token: str,
                    hosts: tuple[str, ...] = _API_HOSTS) -> Resolved:
    if version_id is None:
        if model_id is None:
            raise DownloadError("URL de Civitai sin modelVersionId ni ID de modelo")
        versions = _api_json(f"/api/v1/models/{model_id}", token, hosts).get("modelVersions") or []
        if not versions:
            raise DownloadError(f"El modelo {model_id} no tiene versiones")
        version_id = int(versions[0]["id"])  # la primera es la más reciente
    meta = _api_json(f"/api/v1/model-versions/{version_id}", token, hosts)
    files = meta.get("files") or []
    if not files:
        raise DownloadError(f"La versión {version_id} no lista archivos")
    f = next((x for x in files if x.get("primary")), files[0])
    name, url = f.get("name"), f.get("downloadUrl")
    if not name or not url:
        raise DownloadError(f"Metadatos incompletos en la versión {version_id}")
    kind = classify((meta.get("model") or {}).get("type"))
    fmt = (f.get("metadata") or {}).get("format")
    return Resolved(url, with_extension(name, fmt, kind), kind, fmt, f.get("sizeKB"))


def filename_from_disposition(value: str) -> str | None:
    m = re.search(r"filename\*\s*=\s*(?:[\w-]+'[\w-]*')?([^;]+)", value, re.I)
    if m:
        return Path(urllib.parse.unquote(m.group(1).strip().strip('"'))).name or None
    m = re.search(r'filename\s*=\s*"?([^";]+)"?', value, re.I)
    return Path(urllib.parse.unquote(m.group(1).strip())).name or None if m else None


def filename_from_location(location: str) -> str | None:
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(location).query)
    v = q.get("response-content-disposition")
    return filename_from_disposition(v[0]) if v else None


def guess_filename(url: str, token: str = "") -> str | None:
    """Nombre real del archivo: Content-Disposition o el de la redirección al CDN (sin descargar nada)."""
    headers = {"User-Agent": _UA}
    if token and _is_civitai_url(url):
        headers["Authorization"] = f"Bearer {token}"
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(urllib.request.Request(url, headers=headers), timeout=30) as r:
            cd = r.headers.get("Content-Disposition")
            return filename_from_disposition(cd) if cd else None
    except urllib.error.HTTPError as e:
        loc = e.headers.get("Location") if e.headers else None
        cd = e.headers.get("Content-Disposition") if e.headers else None
        return (filename_from_location(loc) if loc else None) or (filename_from_disposition(cd) if cd else None)
    except (urllib.error.URLError, TimeoutError):
        return None


def sniff_extension(path: Path, kind: str | None = None) -> str | None:
    """Extensión según el contenido: safetensors (cabecera JSON) o pickle/zip de PyTorch."""
    try:
        with open(path, "rb") as fh:
            head = fh.read(64)
        size = path.stat().st_size
    except OSError:
        return None
    n = int.from_bytes(head[:8], "little")
    if 0 < n < 200_000_000 and head[8:9] == b"{" and size >= 8 + n:
        return ".safetensors"
    if head[:2] == b"PK" or head[:1] == b"\x80":
        return ".ckpt" if kind == "checkpoint" else ".pt"
    return None


def repair_names(shared: Path, token: str = "", online: bool = True) -> list[str]:
    """Arregla archivos sin extensión (p. ej. '12345') en las carpetas compartidas, según su contenido.
    Si el nombre es solo dígitos, intenta recuperar el nombre real de Civitai (era el ID de versión)."""
    msgs: list[str] = []
    for kind, rel in SHARED_SUBDIRS.items():
        d = shared / rel
        if not d.is_dir():
            continue
        for f in sorted(d.iterdir()):
            if not f.is_file() or f.suffix or f.name.startswith("."):
                continue
            bad = validate_download(f)
            if bad:
                msgs.append(f"✘ {f.name}: {bad} -> bórralo y descárgalo de nuevo")
                continue
            ext = sniff_extension(f, kind)
            if not ext:
                msgs.append(f"? {f.name}: no pude deducir el formato")
                continue
            new = f.name + ext
            if online and f.name.isdigit():
                try:
                    real = resolve_civitai(int(f.name), None, token).filename
                    if real.lower().endswith(MODEL_EXTS):
                        new = real
                except DownloadError:
                    pass
            target = d / new
            if target.exists():
                msgs.append(f"? {f.name}: ya existe {new}; no renombro")
                continue
            f.rename(target)
            msgs.append(f"✔ {f.name} -> {new}")
    return msgs


def _basename(url: str) -> str:
    return Path(urllib.parse.unquote(urllib.parse.urlsplit(url).path)).name


def _is_civitai_url(url: str) -> bool:
    return urllib.parse.urlsplit(url).hostname in CIVITAI_HOSTS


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
        bad = validate_download(target)
        if bad is None:
            say(f"  = ya existe  {target.name}")
            return target
        say(f"  ! {target.name} existe pero es inválido ({bad}); lo descargo de nuevo")
        target.unlink(missing_ok=True)
    attempts: list[tuple[str, list[str]]] = []
    if shutil.which("aria2c"):
        attempts.append(("aria2", ["aria2c", "-c", "-x16", "-s16", "-k1M", "--console-log-level=error",
                                   "--summary-interval=0", "--auto-file-renaming=false", "--allow-overwrite=true",
                                   "-d", str(dest_dir), "-o", filename, with_token(url, token)]))
    auth = ["-H", f"Authorization: Bearer {token}"] if token and _is_civitai_url(url) else []
    attempts.append(("curl", ["curl", "-fSL", "--retry", "3", *auth, "-o", str(target), url]))
    errors: list[str] = []
    t0 = time.time()
    for name, cmd in attempts:
        try:
            run(cmd, quiet=True)
            if target.is_file() and target.stat().st_size > 0:
                return target
            errors.append(f"{name}: descarga vacía")
        except CommandError as exc:
            errors.append(f"{name}: {brief(exc)}")
        target.unlink(missing_ok=True)  # no reanudar basura entre intentos
        control.unlink(missing_ok=True)
    raise DownloadError(f"{filename} -> " + " | ".join(errors) + f" | sondeo: {probe(url, token)}")


def _alt_urls(url: str) -> list[str]:
    """La URL tal cual y la misma ruta en los otros espejos de Civitai (SFW .com / catálogo completo .red)."""
    p = urllib.parse.urlsplit(url)
    if p.hostname not in CIVITAI_HOSTS:
        return [url]
    out = [url]
    for h in _API_HOSTS:
        alt = urllib.parse.urlunsplit(p._replace(netloc=h))
        if alt not in out and p.hostname.removeprefix("www.") != h:
            out.append(alt)
    return out


def _finish(path: Path, kind: str | None, expected_kb: float | None) -> Path:
    """Valida el contenido; si no tiene extensión de modelo, la deduce del contenido."""
    bad = validate_download(path, expected_kb if path.suffix.lower() in MODEL_EXTS else None)
    if bad:
        raise DownloadError(f"{path.name}: {bad}")
    if not path.name.lower().endswith(MODEL_EXTS):
        ext = sniff_extension(path, kind)
        if not ext:
            raise DownloadError(f"{path.name}: sin extensión y no reconozco el formato; añade |nombre.safetensors")
        new = path.with_name(path.name + ext)
        path.rename(new)
        say(f"  ↻ {path.name} -> {new.name}")
        path = new
        bad = validate_download(path, expected_kb)
        if bad:
            raise DownloadError(f"{path.name}: {bad}")
    return path


def download_entry(entry: Entry, shared: Path, token: str) -> Path:
    register_secret(token)
    expected_kb: float | None = None
    if is_civitai(entry.ref):
        v, m = parse_civitai(entry.ref)
        hosts = tuple(dict.fromkeys((*_API_HOSTS, _host(entry.ref)))) if _host(entry.ref) in CIVITAI_HOSTS else _API_HOSTS
        res = resolve_civitai(v, m, token, hosts)
        kind = entry.kind or res.kind
        if entry.kind and res.kind and entry.kind != res.kind:
            say(f"! Civitai dice que {res.filename} es '{res.kind}' pero está en la lista '{entry.kind}'; respeto tu lista.")
        if kind is None:
            raise DownloadError(f"No sé dónde va {res.filename}; usa el prefijo tipo::  ({', '.join(KINDS)})")
        name = entry.filename or res.filename
        if not name.lower().endswith(MODEL_EXTS):
            name = guess_filename(res.url, token) or name
        urls, expected_kb, tok = _alt_urls(res.url), res.size_kb, token
    else:
        kind, tok = entry.kind or "checkpoint", ""
        name = entry.filename or guess_filename(entry.ref) or _basename(entry.ref)
        if not name:
            raise DownloadError(f"No pude deducir el nombre de {entry.ref}; añade |nombre.ext")
        urls = [entry.ref]
    dest = shared / SHARED_SUBDIRS[kind]
    errors: list[str] = []
    for url in urls:
        try:
            t0 = time.time()
            path = _finish(fetch(url, dest, name, tok), kind, expected_kb)
            mb, dt = path.stat().st_size / 1e6, max(time.time() - t0, 0.01)
            say(f"  ✔ {path.name}  {mb:,.1f} MB  {dt:,.0f}s ({mb / dt:,.0f} MB/s)  -> {'/'.join(dest.parts[-2:])}")
            return path
        except DownloadError as exc:
            Path(dest / name).unlink(missing_ok=True)
            errors.append(f"{urllib.parse.urlsplit(url).hostname}: {exc}")
    raise DownloadError(" || ".join(errors))
