from __future__ import annotations

import os
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

from . import installer as ins
from . import tunnel
from .config import UIS, Config
from .downloader import download_entry, parse_entries
from .keys import get_key
from .util import mask, say


def _report(title: str, results: list[ins.Result]) -> None:
    say(f"\n== {title} ==")
    for r in results:
        say(f"  [{'OK' if r.ok else '!!'}] {r.label}: {r.detail}")


def _wait_port(port: int, proc: subprocess.Popen, timeout: float = 1800.0) -> bool:
    end = time.time() + timeout
    while time.time() < end and proc.poll() is None:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                return True
        except OSError:
            time.sleep(2)
    return False


def run(cfg: Config) -> int:
    cfg.validate()
    spec = UIS[cfg.ui]
    say(f"UI: {spec.label} | python {spec.python} | GPU: {ins.check_gpu()}")
    if spec.note:
        say(f"Nota: {spec.note}")

    # Keys primero, para no dejarte esperando después de 10 minutos de instalación.
    civitai = get_key("CIVITAI_API_KEY", "Civitai API key (civitai.com/user/account)", required=False)
    zrok_token = get_key("ZROK_TOKEN", "zrok token (zrok enable)", required=True) if cfg.use_zrok else ""

    work = Path(cfg.workdir)
    ui_dir, venv, shared = work / cfg.ui, work / "venvs" / cfg.ui, work / "shared"
    uv = ins.ensure_tools()

    ins.clone_ui(spec, cfg.ref, ui_dir, cfg.update)
    py = ins.make_venv(spec, venv, uv)
    ins.link_shared(ui_dir, shared)

    ext = ins.install_extensions(ui_dir, cfg.ui, cfg.extensions, cfg.extra_extension_urls, cfg.update)
    if cfg.latent_modifier:
        ext.append(ins.check_latent_modifier(ui_dir, cfg.ui))
    _report("Extensiones", ext)

    if cfg.preinstall_embeddings:
        _report("Embeddings", ins.install_embeddings(shared, civitai))

    dl: list[ins.Result] = []
    for e in parse_entries(cfg.downloads):
        try:
            p = download_entry(e, shared, civitai)
            dl.append(ins.Result(e.ref, True, p.name))
        except Exception as exc:
            dl.append(ins.Result(e.ref, False, str(exc).splitlines()[0]))
    if dl:
        _report("Descargas", dl)

    env = {**os.environ,
           "COMMANDLINE_ARGS": ins.build_commandline(spec, cfg),
           "VIRTUAL_ENV": str(venv),
           "PATH": f"{venv / 'bin'}{os.pathsep}{os.environ['PATH']}",
           "PYTHONUNBUFFERED": "1", "GIT_TERMINAL_PROMPT": "0"}
    if cfg.torch_command:
        env["TORCH_COMMAND"] = cfg.torch_command
    from .util import register_secret
    if cfg.gradio_auth:
        register_secret(cfg.gradio_auth.split(":", 1)[1])

    say("\nLanzando WebUI (la primera vez instala torch y dependencias: paciencia)...\n")
    web = subprocess.Popen([str(py), "launch.py"], cwd=ui_dir, env=env, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, text=True, bufsize=1, errors="replace")

    def pump() -> None:
        assert web.stdout is not None
        for line in web.stdout:
            print(mask(line), end="", flush=True)

    threading.Thread(target=pump, daemon=True).start()
    share_proc = None
    try:
        if not _wait_port(cfg.port, web):
            say(f"\nLa WebUI terminó (rc={web.poll()}) antes de abrir el puerto {cfg.port}. Revisa el log de arriba.")
            return web.poll() or 1
        say(f"\nWebUI escuchando en http://127.0.0.1:{cfg.port}")
        if cfg.use_zrok:
            z = tunnel.install_zrok(work / "bin", cfg.zrok_version)
            tunnel.enable(z, zrok_token)
            share_proc, url = tunnel.share(z, cfg.port)
            say(f"\n>>> URL pública (zrok): {url}\n")
            if not cfg.gradio_auth:
                say("! Cualquiera con esa URL puede usar tu WebUI. Usa gradio_auth para protegerla.")
        return web.wait()
    except KeyboardInterrupt:
        say("\nInterrumpido.")
        return 130
    finally:
        for p in (share_proc, web):
            if p and p.poll() is None:
                p.terminate()
