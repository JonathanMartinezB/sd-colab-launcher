from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tarfile
import threading
import time
import urllib.request
from pathlib import Path

from .util import mask, register_secret, run, say

_ENDPOINT = re.compile(r"endpoints?:\s*(\S+)", re.I)
_LEGACY = re.compile(r"https://[A-Za-z0-9.-]*zrok[A-Za-z0-9.-]*[^\s\"']*")
_SHARE_HOST = re.compile(r"[A-Za-z0-9-]+\.shares?\.zrok\.io")


def extract_zrok_url(line: str) -> str | None:
    """zrok 2.x --headless emite JSON (slog): el host va en 'msg', sin esquema."""
    text = line
    try:
        obj = json.loads(line)
        if isinstance(obj, dict):
            text = str(obj.get("msg", ""))
    except ValueError:
        pass
    m = _ENDPOINT.search(text)
    if m:
        cand = m.group(1).strip().rstrip(".,)")
        if "." in cand:
            return cand if cand.startswith("http") else f"https://{cand}"
    m = _LEGACY.search(text)
    if m:
        return m.group(0).rstrip(".,)")
    m = _SHARE_HOST.search(text)
    return f"https://{m.group(0)}" if m else None


def pick_asset(names: list[str]) -> str | None:
    for n in names:
        low = n.lower()
        if "linux" in low and "amd64" in low and low.endswith(".tar.gz"):
            return n
    return None


def _download(url: str, dest: Path) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": "sd-colab-launcher"})
    with urllib.request.urlopen(req, timeout=120) as r, open(dest, "wb") as fh:
        shutil.copyfileobj(r, fh)


def install_zrok(bin_dir: Path, version: str = "") -> Path:
    exe = bin_dir / "zrok"
    if exe.is_file():
        return exe
    bin_dir.mkdir(parents=True, exist_ok=True)
    tgz = bin_dir / "zrok.tar.gz"
    if version:  # ASSUMED: patrón de nombre zrok_<ver>_linux_amd64.tar.gz
        v = version.lstrip("v")
        url = f"https://github.com/openziti/zrok/releases/download/v{v}/zrok_{v}_linux_amd64.tar.gz"
    else:
        req = urllib.request.Request("https://api.github.com/repos/openziti/zrok/releases/latest",
                                     headers={"User-Agent": "sd-colab-launcher"})
        with urllib.request.urlopen(req, timeout=30) as r:
            rel = json.load(r)
        assets = {a["name"]: a["browser_download_url"] for a in rel.get("assets", [])}
        name = pick_asset(list(assets))
        if not name:
            raise RuntimeError(f"Sin asset linux/amd64 en la release {rel.get('tag_name')}; fija zrok_version")
        url = assets[name]
    say(f"Descargando zrok: {url}")
    _download(url, tgz)
    with tarfile.open(tgz) as tf:
        try:
            tf.extractall(bin_dir / "x", filter="data")
        except TypeError:  # Python < 3.12 sin filter
            tf.extractall(bin_dir / "x")
    tgz.unlink(missing_ok=True)
    found = next((p for p in (bin_dir / "x").rglob("*")
                  if p.is_file() and p.name.startswith("zrok") and os.access(p, os.X_OK)), None)
    if found is None:
        raise RuntimeError("No encontré el ejecutable zrok dentro del tar.gz")
    shutil.copy2(found, exe)
    exe.chmod(0o755)
    shutil.rmtree(bin_dir / "x", ignore_errors=True)
    return exe


def enable(zrok: Path, token: str) -> None:
    register_secret(token)
    run([str(zrok), "disable"], check=False, quiet=True)  # ignora "no estaba habilitado"
    run([str(zrok), "enable", token, "--headless"], quiet=True)


def share(zrok: Path, port: int, timeout: float = 90.0) -> tuple[subprocess.Popen, str]:
    proc = subprocess.Popen([str(zrok), "share", "public", "--headless", f"127.0.0.1:{port}"],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            bufsize=1, errors="replace")
    assert proc.stdout is not None
    found: list[str] = []
    lines: list[str] = []

    def pump() -> None:
        for line in proc.stdout:  # type: ignore[union-attr]
            lines.append(line)
            if not found and (u := extract_zrok_url(line)):
                found.append(u)

    threading.Thread(target=pump, daemon=True).start()
    deadline = time.time() + timeout
    while time.time() < deadline and not found and proc.poll() is None:
        time.sleep(0.5)
    if not found:
        tail = mask("".join(lines[-15:]))
        proc.terminate()
        raise RuntimeError(f"zrok no devolvió URL pública.\n{tail}")
    return proc, found[0]
