"""Contenido propio del usuario: lista de tags para TagComplete (CSV) y wildcards (zip)."""
from __future__ import annotations

import csv
import json
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit

from .installer import Result, set_config_key
from .util import run

TAGCOMPLETE_DIR = "a1111-sd-webui-tagcomplete"      # nombre del repo clonado
WILDCARDS_EXT_DIR = "sd-dynamic-prompts"            # wildcards/ dentro de esta extensión (README de Dynamic Prompts)
SHIPPED_TAG_FILES = {"danbooru.csv", "e621.csv", "extra-quality-tags.csv"}
MAX_ZIP_BYTES, MAX_ZIP_FILES, MAX_CSV_BYTES = 2 * 1024**3, 200_000, 300 * 1024**2
_JUNK = {".ds_store", "thumbs.db", "desktop.ini"}
_GDRIVE_HOSTS = {"drive.google.com", "docs.google.com", "drive.usercontent.google.com"}


def is_gdrive(url: str) -> bool:
    return (urlsplit(url).hostname or "").lower() in _GDRIVE_HOSTS


def fetch_any(url: str, dest: Path) -> Path:
    """Descarga una URL directa (curl) o un enlace de Google Drive (gdown --fuzzy)."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.unlink(missing_ok=True)
    if is_gdrive(url):
        if subprocess.run([sys.executable, "-c", "import gdown"], capture_output=True).returncode != 0:
            run([sys.executable, "-m", "pip", "install", "-q", "gdown"], quiet=True)
        run([sys.executable, "-m", "gdown", "--fuzzy", url, "-O", str(dest)], quiet=True)
    else:
        run(["curl", "-fSL", "--retry", "3", "-A", "Mozilla/5.0", "-o", str(dest), url], quiet=True)
    if not dest.is_file() or dest.stat().st_size == 0:
        raise RuntimeError("descarga vacía")
    return dest


# ---------------- lista de tags ----------------
def safe_csv_name(name: str, url: str = "") -> str:
    base = name.strip() or Path(unquote(urlsplit(url).path)).name or "custom_tags.csv"
    n = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._") or "custom_tags"
    if not n.lower().endswith(".csv"):
        n += ".csv"
    return f"mis_{n}" if n.lower() in SHIPPED_TAG_FILES else n   # no pisar los CSV que trae la extensión


def validate_tag_csv(path: Path) -> tuple[int, list[str]]:
    """-> (filas, avisos). ValueError si no es un CSV utilizable. Formato esperado: tag,tipo,conteo[,alias]."""
    if path.stat().st_size > MAX_CSV_BYTES:
        raise ValueError(f"demasiado grande ({path.stat().st_size / 1e6:.0f} MB)")
    if path.read_bytes()[:4096].lstrip()[:1] == b"<":
        raise ValueError("es una página HTML, no un CSV (enlace caducado o sin permiso)")
    rows = typed = sampled = 0
    with open(path, newline="", encoding="utf-8-sig", errors="replace") as fh:
        for row in csv.reader(fh):
            if not row:
                continue
            rows += 1
            if sampled < 2000:
                sampled += 1
                typed += len(row) >= 2 and row[1].strip().lstrip("-").isdigit()
    if rows == 0:
        raise ValueError("vacío")
    warnings = []
    if typed / sampled < 0.8:
        warnings.append("la 2.ª columna no parece el tipo numérico (formato: tag,tipo,conteo[,alias]); "
                        "TagComplete puede colorear u ordenar mal")
    return rows, warnings


def install_tag_csv(ui_dir: Path, src: Path, name: str = "", url: str = "") -> Result:
    tags_dir = ui_dir / "extensions" / TAGCOMPLETE_DIR / "tags"
    if not tags_dir.is_dir():
        return Result("tags_csv", False, f"no existe {tags_dir}; instala TagComplete (celda 4)")
    try:
        rows, warns = validate_tag_csv(src)
    except ValueError as exc:
        return Result("tags_csv", False, str(exc))
    fname = safe_csv_name(name, url)
    data = src.read_bytes()
    (tags_dir / fname).write_bytes(data[3:] if data.startswith(b"\xef\xbb\xbf") else data)   # sin BOM
    stem = fname[:-4]
    colors = tags_dir / "colors.json"
    try:   # colores por tipo: se copian los de danbooru para el archivo nuevo
        cj = json.loads(colors.read_text(encoding="utf-8"))
        if stem not in cj and "danbooru" in cj:
            cj[stem] = cj["danbooru"]
            colors.write_text(json.dumps(cj, indent=4, ensure_ascii=False), encoding="utf-8")
    except (OSError, ValueError):
        warns.append("no pude actualizar colors.json (se usarán los colores por defecto)")
    err = set_config_key(ui_dir, "tac_tagFile", fname)
    if err:
        return Result("tags_csv", False, f"copiado a tags/{fname} pero {err}")
    extra = f" · avisos: {'; '.join(warns)}" if warns else ""
    return Result("tags_csv", True, f"{rows:,} filas -> tags/{fname}; es el archivo principal (tac_tagFile){extra}")


# ---------------- wildcards (zip) ----------------
def _entry_name(info: zipfile.ZipInfo) -> str:
    name = info.filename
    if not info.flag_bits & 0x800:        # sin flag UTF-8 zipfile asume cp437: intenta recuperar UTF-8
        try:
            name = info.orig_filename.encode("cp437").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            pass
    return name.replace("\\", "/")


def extract_zip_safe(zip_path: Path, dest: Path) -> int:
    """Extrae a mano rechazando rutas fuera de dest, zips enormes y basura de macOS/Windows."""
    count = 0
    root = dest.resolve()
    with zipfile.ZipFile(zip_path) as z:
        infos = z.infolist()
        if len(infos) > MAX_ZIP_FILES:
            raise ValueError(f"demasiados archivos ({len(infos)})")
        if sum(i.file_size for i in infos) > MAX_ZIP_BYTES:
            raise ValueError("el contenido descomprimido supera 2 GB")
        for info in infos:
            name = _entry_name(info)
            parts = PurePosixPath(name).parts
            if info.is_dir() or not parts or parts[0] == "__MACOSX" or parts[-1].lower() in _JUNK:
                continue
            target = (dest / Path(*parts)).resolve()
            if root not in target.parents:
                raise ValueError(f"ruta peligrosa en el zip: {name!r}")
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as src, open(target, "wb") as out:
                shutil.copyfileobj(src, out)
            count += 1
    return count


def install_wildcards_zip(ui_dir: Path, zip_path: Path) -> Result:
    target = ui_dir / "extensions" / WILDCARDS_EXT_DIR / "wildcards"
    if not target.parent.is_dir():
        return Result("wildcards", False, f"no existe extensions/{WILDCARDS_EXT_DIR}; instala Dynamic Prompts (celda 4)")
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        try:
            n = extract_zip_safe(zip_path, tmp_dir)
        except zipfile.BadZipFile:
            return Result("wildcards", False, "no es un zip válido (¿enlace caducado o página HTML?)")
        except (ValueError, RuntimeError) as exc:   # RuntimeError: zip con contraseña
            return Result("wildcards", False, f"zip rechazado: {exc}")
        entries = list(tmp_dir.iterdir())
        base = entries[0] if len(entries) == 1 and entries[0].is_dir() and entries[0].name.lower() in ("wildcards", "wildcard") else tmp_dir
        txt = sum(1 for _ in base.rglob("*.txt"))
        others = n - txt
        folders = sum(1 for p in base.rglob("*") if p.is_dir())
        target.mkdir(parents=True, exist_ok=True)
        shutil.copytree(base, target, dirs_exist_ok=True)
    if txt == 0:
        return Result("wildcards", False, f"el zip no contiene archivos .txt ({n} archivos en total)")
    return Result("wildcards", True, f"{txt} archivos .txt (+{others} otros), {folders} carpetas -> "
                                      f"extensions/{WILDCARDS_EXT_DIR}/wildcards")
