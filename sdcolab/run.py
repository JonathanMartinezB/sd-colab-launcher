"""Etapas independientes (una por celda del notebook) y `run()` que las encadena."""
from __future__ import annotations

import os
import socket
import subprocess
import threading
import time
from collections import deque
from pathlib import Path

from . import installer as ins
from . import tunnel
from .config import EXTENSIONS, UIS, Config
from .downloader import download_entry, parse_entries
from .keys import get_key
from .util import brief, mask, register_secret, say


def paths(cfg: Config) -> tuple[Path, Path, Path]:
    work = Path(cfg.workdir)
    return work / cfg.ui, work / "venvs" / cfg.ui, work / "shared"


def _report(title: str, results: list[ins.Result]) -> None:
    say(f"\n== {title} ==")
    for r in results:
        say(f"  [{'OK' if r.ok else '!!'}] {r.label}: {r.detail}")


def _require_ui(cfg: Config) -> tuple[Path, Path, Path]:
    ui_dir, venv, shared = paths(cfg)
    if not (ui_dir / "launch.py").is_file() or not ins.venv_python(venv).exists():
        raise SystemExit(f"La UI '{cfg.ui}' no está instalada. Ejecuta primero la celda 'Instalar WebUI'.")
    return ui_dir, venv, shared


def _civitai_key() -> str:
    return get_key("CIVITAI_API_KEY", "Civitai API key", required=False, ask=False)


def install_ui(cfg: Config) -> None:
    cfg.validate()
    spec = UIS[cfg.ui]
    say(f"UI: {spec.label} | GPU: {ins.check_gpu()}")
    if spec.note:
        say(f"Nota: {spec.note}")
    ui_dir, venv, shared = paths(cfg)
    uv = ins.ensure_tools()
    ins.clone_ui(spec, cfg.ref, ui_dir, cfg.update)
    detected = ins.detect_python(ui_dir)
    pyver = cfg.python.strip() or detected or spec.python
    origin = "tuyo" if cfg.python.strip() else ("detectado en la UI" if detected else "por defecto del lanzador")
    say(f"Python {pyver} ({origin})")
    py = ins.make_venv(spec, venv, uv, pyver)
    ins.link_shared(ui_dir, shared)
    ins.install_pip(uv, py, cfg.extra_pip)
    say(f"\nUI lista en {ui_dir}")


def install_extensions(cfg: Config) -> None:
    cfg.validate()
    ui_dir, _, _ = _require_ui(cfg)
    extra, ignored = ins.parse_extension_lines(cfg.extra_extensions)
    for line in ignored:
        say(f"! línea sin URL ignorada: {line!r}")
    res = ins.install_extensions(ui_dir, cfg.ui, cfg.extensions, tuple(extra), cfg.update)
    if "latent_modifier" in cfg.extensions or cfg.ui != "reforge":
        res.append(ins.check_builtin_latent(ui_dir, cfg.ui))
    _report("Extensiones", res)


def install_embeddings(cfg: Config) -> None:
    _, _, shared = paths(cfg)
    token = _civitai_key()
    res = ins.install_embeddings(shared, token, cfg.preinstall_embeddings)
    for e in parse_entries(cfg.embeddings, "embedding"):
        try:
            res.append(ins.Result(e.ref, True, download_entry(e, shared, token).name))
        except Exception as exc:
            res.append(ins.Result(e.ref, False, brief(exc)))
    _report("Embeddings", res)


def download_models(cfg: Config) -> None:
    _, _, shared = paths(cfg)
    token = _civitai_key()
    if not token:
        say("! Sin CIVITAI_API_KEY: solo funcionarán descargas públicas (pega la key en la celda 2).")
    res: list[ins.Result] = []
    groups = (("checkpoint", cfg.checkpoints), ("lora", cfg.loras), ("vae", cfg.vaes),
              ("controlnet", cfg.controlnets), ("upscaler", cfg.upscalers))
    for kind, text in groups:
        for e in parse_entries(text, kind):
            try:
                res.append(ins.Result(f"{kind}: {e.ref}", True, download_entry(e, shared, token).name))
            except Exception as exc:
                res.append(ins.Result(f"{kind}: {e.ref}", False, brief(exc)))
    if res:
        _report("Modelos", res)
    else:
        say("Nada que descargar: las listas están vacías.")


def _wait_port(port: int, proc: subprocess.Popen, timeout: float = 1800.0) -> bool:
    end = time.time() + timeout
    while time.time() < end and proc.poll() is None:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                return True
        except OSError:
            time.sleep(2)
    return False


def launch(cfg: Config) -> int:
    cfg.validate()
    spec = UIS[cfg.ui]
    ui_dir, venv, _ = _require_ui(cfg)
    zrok_token = get_key("ZROK_TOKEN", "zrok token", required=True) if cfg.use_zrok else ""
    env = ins.uv_env()
    env.update({"COMMANDLINE_ARGS": ins.build_commandline(spec, cfg), "VIRTUAL_ENV": str(venv),
                "PATH": f"{venv / 'bin'}{os.pathsep}{os.environ['PATH']}",
                "PYTHONUNBUFFERED": "1", "GIT_TERMINAL_PROMPT": "0"})
    if cfg.torch_command:
        env["TORCH_COMMAND"] = cfg.torch_command
    if cfg.gradio_auth:
        register_secret(cfg.gradio_auth.split(":", 1)[1])

    say("\nLanzando WebUI (la primera vez instala torch y dependencias: paciencia)...\n")
    web = subprocess.Popen([str(ins.venv_python(venv)), "launch.py"], cwd=ui_dir, env=env,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                           bufsize=1, errors="replace")
    tail: deque[str] = deque(maxlen=80)

    def pump() -> None:
        assert web.stdout is not None
        for line in web.stdout:
            tail.append(line)
            print(mask(line), end="", flush=True)

    threading.Thread(target=pump, daemon=True).start()
    share_proc = None
    try:
        if not _wait_port(cfg.port, web):
            time.sleep(1)
            say(f"\nLa WebUI terminó (rc={web.poll()}) antes de abrir el puerto {cfg.port}.")
            if any("Couldn't install torch" in ln for ln in tail):
                say("Falló la instalación de torch. Pon en TORCH_COMMAND (celda 3) un comando pip con versiones que "
                    "existan para tu Python, p. ej.: pip install torch==X torchvision==Y "
                    "--extra-index-url https://download.pytorch.org/whl/cuNNN")
            return web.poll() or 1
        say(f"\nWebUI escuchando en http://127.0.0.1:{cfg.port}")
        if cfg.use_zrok:
            z = tunnel.install_zrok(Path(cfg.workdir) / "bin", cfg.zrok_version)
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


def run(cfg: Config) -> int:
    """Todo seguido (uso por CLI). En el notebook se usan las etapas por separado."""
    install_ui(cfg)
    install_extensions(cfg)
    install_embeddings(cfg)
    download_models(cfg)
    return launch(cfg)
