"""Etapas independientes (una por celda del notebook) y `run()` que las encadena."""
from __future__ import annotations

import os
import re
import shutil
import shutil as _shutil
import socket
import subprocess
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import content
from . import installer as ins
from . import tunnel
from .config import EMBEDDINGS, EXTENSIONS, UIS, Config
from .downloader import Entry, download_entry, parse_entries, repair_names
from .keys import get_key
from .util import brief, mask, register_secret, say

_PRE: dict = {"thread": None, "status": "idle", "detail": "", "notes": []}


def paths(cfg: Config) -> tuple[Path, Path, Path]:
    work = Path(cfg.workdir)
    return work / cfg.ui, work / "venvs" / cfg.ui, work / "shared"


def _report(title: str, results: list[ins.Result]) -> None:
    say(f"\n== {title} ==")
    for r in results:
        say(f"  {'✔' if r.ok else '✘'} {r.label}: {r.detail}")


def _require_ui(cfg: Config) -> tuple[Path, Path, Path]:
    ui_dir, venv, shared = paths(cfg)
    if not (ui_dir / "launch.py").is_file() or not ins.venv_python(venv).exists():
        raise SystemExit(f"La UI '{cfg.ui}' no está instalada. Ejecuta primero la celda 'Instalar WebUI'.")
    return ui_dir, venv, shared


def _civitai_key() -> str:
    return get_key("CIVITAI_API_KEY", "Civitai API key", required=False, ask=False)


def _repair(shared: Path, token: str) -> None:
    fixes = repair_names(shared, token)
    if fixes:
        say("\n== Archivos reparados (sin extensión) ==")
        for m in fixes:
            say(f"  {m}")


_NEW_FAMILIES = re.compile(r"krea[-_ ]?2|moss|anima|z[-_ ]?image|qwen[-_ ]?image|flux[-_.]?2|klein|wan[-_ ]?2|ernie|lumina|chroma",
                           re.I)


def _warn_unsupported(ui: str, names: list[str]) -> None:
    """Estas familias solo figuran en el README de Forge Neo; en otras UIs no hay soporte documentado."""
    hits = [n.split(" (")[0] for n in names if _NEW_FAMILIES.search(n)]
    if hits and ui != "neo":
        say(f"\n! {', '.join(hits)} parece(n) de una familia nueva (Krea 2, Moss, Anima, Z-Image, Qwen-Image...). "
            f"Su soporte solo está documentado en Forge Neo; en '{ui}' probablemente no cargue. Elige 'neo' en la celda 3.")


def _download_many(items: list[tuple[str, Entry]], shared: Path, token: str) -> list[ins.Result]:
    """Descargas en paralelo (3 a la vez); conserva el orden del informe."""
    def one(item: tuple[str, Entry]) -> ins.Result:
        label, e = item
        try:
            p = download_entry(e, shared, token)
            return ins.Result(label, True, f"{p.name} ({p.stat().st_size / 1e6:,.1f} MB)")
        except Exception as exc:
            return ins.Result(label, False, brief(exc))
    with ThreadPoolExecutor(max_workers=3) as ex:
        return list(ex.map(one, items))


# ---------- salidas: copia a Drive y zip ----------
def sync_tree(src: Path, dst: Path) -> int:
    """Copia a dst lo que sea nuevo o distinto en src (no borra nada). Devuelve cuántos archivos copió."""
    n = 0
    if not src.is_dir():
        return 0
    for f in src.rglob("*"):
        if not f.is_file():
            continue
        out = dst / f.relative_to(src)
        try:
            st = f.stat()
            if out.exists():
                so = out.stat()
                if so.st_size == st.st_size and so.st_mtime >= st.st_mtime - 1:
                    continue
            out.parent.mkdir(parents=True, exist_ok=True)
            _shutil.copy2(f, out)
            n += 1
        except OSError:
            continue
    return n


class OutputSync:
    """Hilo que copia cada 20 s las imágenes generadas a otra carpeta (p. ej. Google Drive)."""

    def __init__(self, src: Path, dst: Path, every: float = 20.0):
        self.src, self.dst, self.every = src, dst, every
        self._stop = threading.Event()
        self._t = threading.Thread(target=self._loop, daemon=True)
        self.copied = 0

    def start(self) -> None:
        self.dst.mkdir(parents=True, exist_ok=True)
        self._t.start()

    def _loop(self) -> None:
        warned = False
        while not self._stop.wait(self.every):
            try:
                self.copied += sync_tree(self.src, self.dst)
            except Exception as exc:  # Drive desmontado, cuota llena...
                if not warned:
                    say(f"! La copia a {self.dst} falló: {brief(exc)}")
                    warned = True

    def stop(self) -> None:
        self._stop.set()
        try:
            self.copied += sync_tree(self.src, self.dst)  # última pasada
        except Exception:
            pass


def make_outputs_zip(outputs: Path, dest_dir: Path, ui: str) -> Path | None:
    if not outputs.is_dir() or not any(p.is_file() for p in outputs.rglob("*")):
        return None
    base = dest_dir / f"outputs-{ui}-{time.strftime('%Y%m%d-%H%M%S')}"
    return Path(_shutil.make_archive(str(base), "zip", root_dir=outputs))


def download_outputs_zip(cfg: Config) -> None:
    """Empaqueta las imágenes generadas y las descarga al navegador (Colab). Úsalo con la WebUI parada."""
    ui_dir, _, _ = paths(cfg)
    z = make_outputs_zip(ui_dir / "outputs", Path(cfg.workdir).parent, cfg.ui)
    if z is None:
        say(f"No hay imágenes en {ui_dir / 'outputs'}.")
        return
    say(f"Creado {z} ({z.stat().st_size / 1e6:,.1f} MB)")
    try:
        from google.colab import files  # type: ignore
        files.download(str(z))
    except Exception as exc:
        say(f"No pude iniciar la descarga automática ({brief(exc)}). Descárgalo desde el panel de archivos: {z}")


# ---------- herramientas (celda 1) ----------
def prepare_tools(cfg: Config) -> None:
    """uv, aria2 y zrok en paralelo: son independientes de la UI elegida."""
    jobs = {"uv + aria2": ins.ensure_tools}
    if cfg.use_zrok:
        jobs["zrok"] = lambda: tunnel.install_zrok(Path(cfg.workdir) / "bin", cfg.zrok_version)
    with ThreadPoolExecutor(max_workers=len(jobs)) as ex:
        futs = {name: ex.submit(fn) for name, fn in jobs.items()}
        for name, fut in futs.items():
            try:
                fut.result()
                say(f"  [OK] {name}")
            except Exception as exc:
                say(f"  [!!] {name}: {brief(exc)}")


# ---------- dependencias en segundo plano ----------
def prewarm_status() -> str:
    st, det = _PRE["status"], _PRE["detail"]
    return {"idle": "Dependencias: sin iniciar",
            "running": f"Dependencias: instalando en segundo plano... ({det})",
            "ready": f"Dependencias: listas. {det}".strip(),
            "failed": f"Dependencias: FALLÓ -> {det}"}[st]


_LOG_PROBLEMS = re.compile(r"^(?:Error|ERROR):|Failed to build|Error running install\.py", re.M)


def _prewarm_worker(cfg: Config, ui_dir: Path, venv: Path, phase: str, prev: threading.Thread | None) -> None:
    """phase 'base': torch + requirements (sin extensiones). 'full': además instaladores de extensiones."""
    if prev is not None:
        prev.join()  # nunca dos pip a la vez sobre el mismo venv
    spec = UIS[cfg.ui]
    py = ins.venv_python(venv)
    log = Path(cfg.workdir) / "logs" / f"prewarm-{phase}.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    _PRE.update(status="running", detail=f"fase {phase}: arrancando")
    tail: deque[str] = deque(maxlen=40)
    try:
        if phase == "full":
            uv = shutil.which("uv")
            dep = ins.ensure_reactor_deps(uv, py, ui_dir) if uv else None
            if dep:
                _PRE["notes"].append(f"{'✔' if dep.ok else '✘'} {dep.label}: {dep.detail}")
        flags = " --exit --disable-all-extensions" if phase == "base" else " --exit"
        env = ins.ui_env()
        env.update({"COMMANDLINE_ARGS": ins.build_commandline(spec, cfg) + flags,
                    "VIRTUAL_ENV": str(venv), "PATH": f"{venv / 'bin'}{os.pathsep}{os.environ['PATH']}",
                    "PYTHONUNBUFFERED": "1", "GIT_TERMINAL_PROMPT": "0"})
        if cfg.torch_command:
            env["TORCH_COMMAND"] = cfg.torch_command
        proc = subprocess.Popen([str(py), "launch.py"], cwd=ui_dir, env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, bufsize=1, errors="replace")
        watchdog = threading.Timer(1800, proc.terminate)
        watchdog.start()
        ui_started = False
        assert proc.stdout is not None
        with open(log, "w", encoding="utf-8") as fh:
            for line in proc.stdout:
                fh.write(mask(line))
                fh.flush()
                tail.append(line.rstrip())
                if line.strip():
                    _PRE["detail"] = mask(f"fase {phase}: {line.strip()[:100]}")
                if "Running on local URL" in line:  # --exit no soportado: la UI arrancó; ya hay deps
                    ui_started = True
                    proc.terminate()
        rc = proc.wait()
        watchdog.cancel()
        if phase == "full" and _LOG_PROBLEMS.search(log.read_text(encoding="utf-8", errors="replace")):
            _PRE["notes"].append(f"! Hubo errores de instalación en extensiones; revisa {log}")
        if ui_started or rc == 0:
            _PRE.update(status="ready", detail="(la UI no soportó --exit y arrancó; deps instaladas)" if ui_started else "")
        else:
            _PRE.update(status="failed", detail=mask(" | ".join(list(tail)[-3:]))[:400])
    except Exception as exc:
        _PRE.update(status="failed", detail=brief(exc))


def start_prewarm(cfg: Config, ui_dir: Path, venv: Path, phase: str = "base") -> None:
    cur = _PRE["thread"]
    prev = cur if (cur is not None and cur.is_alive()) else None
    if prev is not None and phase == "base":
        say("Ya hay una instalación de dependencias en curso.")
        return
    if phase == "base":
        _PRE["notes"] = []
    _PRE.update(status="running", detail=f"fase {phase}: en cola")
    t = threading.Thread(target=_prewarm_worker, args=(cfg, ui_dir, venv, phase, prev), daemon=True)
    _PRE["thread"] = t
    t.start()
    logs = Path(cfg.workdir) / "logs"
    if phase == "base":
        say(f"Dependencias (torch, requirements): instalando en SEGUNDO PLANO. Sigue con las celdas 4-6.\nLogs: {logs}")
    else:
        say(f"Instaladores de extensiones: en SEGUNDO PLANO (tras las dependencias base). Logs: {logs}")


def wait_prewarm() -> None:
    t = _PRE["thread"]
    if t and t.is_alive():
        say("Esperando a que terminen las dependencias en segundo plano...")
        while t.is_alive():
            t.join(20)
            if t.is_alive():
                say(f"  ⏳ {_PRE['detail']}")
    for note in _PRE["notes"]:
        say(f"  {note}")
    if _PRE["status"] == "failed":
        say(f"! {prewarm_status()}\n  Sigo: el lanzamiento reintentará y mostrará el error completo.")
    elif _PRE["status"] == "ready":
        say("Dependencias listas.")


# ---------- etapas ----------
def _drive_outputs(cfg: Config, ui_dir: Path) -> None:
    try:
        from google.colab import drive  # type: ignore
        drive.mount("/content/drive")
    except Exception as exc:
        say(f"  ✘ No pude montar Google Drive ({brief(exc)}); las imágenes quedarán solo en el runtime.")
        return
    _report("Outputs en Drive", [ins.link_outputs(ui_dir, Path("/content/drive/MyDrive/sd-outputs") / cfg.ui)])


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
    ins.link_shared(ui_dir, shared, cfg.ui)
    ins.install_pip(uv, py, cfg.extra_pip)
    if cfg.drive_outputs:
        _drive_outputs(cfg, ui_dir)
    say(f"\nUI lista en {ui_dir}")
    if cfg.prewarm:
        start_prewarm(cfg, ui_dir, venv)


def install_extensions(cfg: Config) -> None:
    cfg.validate()
    ui_dir, venv, _ = _require_ui(cfg)
    extra, ignored = ins.parse_extension_lines(cfg.extra_extensions)
    for line in ignored:
        say(f"! línea sin URL ignorada: {line!r}")
    res = ins.install_extensions(ui_dir, cfg.ui, cfg.extensions, tuple(extra), cfg.update)
    res.append(ins.check_builtin_latent(ui_dir, cfg.ui))
    if cfg.adaptive_ui:
        res.append(ins.install_adaptive_ui(ui_dir, cfg.adaptive_layout))
    if cfg.gradio_theme.strip():
        res.append(ins.apply_theme_setting(ui_dir, cfg.gradio_theme.strip()))
    if cfg.gallery_height.strip():
        res.append(ins.apply_gallery_settings(ui_dir, cfg.gallery_height.strip()))
    _report("Extensiones", res)
    if cfg.prewarm:
        start_prewarm(cfg, ui_dir, venv, "full")
    say(prewarm_status())


def install_content(cfg: Config) -> None:
    """Tu lista de tags (principal en TagComplete) y tus wildcards (zip) en Dynamic Prompts."""
    cfg.validate()
    ui_dir, _, _ = _require_ui(cfg)
    work = Path(cfg.workdir) / "downloads"
    res: list[ins.Result] = []
    jobs = []
    if cfg.tags_csv_url.strip():
        jobs.append(("tags_csv", "tagcomplete", cfg.tags_csv_url.strip(), work / "tags.csv",
                     lambda src, u=cfg.tags_csv_url.strip(): content.install_tag_csv(ui_dir, src, cfg.tags_csv_name, u)))
    if cfg.wildcards_zip_url.strip():
        jobs.append(("wildcards", "dynamic_prompts", cfg.wildcards_zip_url.strip(), work / "wildcards.zip",
                     lambda src: content.install_wildcards_zip(ui_dir, src)))
    if not jobs:
        say("Nada que instalar: pon la URL del CSV y/o del zip de wildcards.")
        return
    for label, ext, url, dest, installer in jobs:
        spec = EXTENSIONS[ext]
        if not (ui_dir / "extensions" / ins.repo_name(spec.url_for(cfg.ui))).is_dir():
            res += ins.install_extensions(ui_dir, cfg.ui, (ext,), (), cfg.update)   # falta la extensión: se instala
        try:
            res.append(installer(content.fetch_any(url, dest)))
        except Exception as exc:
            hint = " (en Drive, el archivo debe estar compartido como 'Cualquier persona con el enlace')" if content.is_gdrive(url) else ""
            res.append(ins.Result(label, False, f"descarga fallida: {brief(exc)}{hint}"))
    _report("Tags y wildcards", res)
    say(prewarm_status())


def install_embeddings(cfg: Config) -> None:
    _, _, shared = paths(cfg)
    token = _civitai_key()
    items = [(e.name, Entry("embedding", str(e.civitai_version_id))) for e in
             (EMBEDDINGS if cfg.preinstall_embeddings else ())]
    items += [(e.ref, e) for e in parse_entries(cfg.embeddings, "embedding")]
    if items:
        _report("Embeddings", _download_many(items, shared, token))
    else:
        say("Sin embeddings que descargar.")
    say(prewarm_status())


def download_models(cfg: Config) -> None:
    _, _, shared = paths(cfg)
    token = _civitai_key()
    if not token:
        say("! Sin CIVITAI_API_KEY: solo funcionarán descargas públicas (pégala en la celda 2).")
    _repair(shared, token)
    items: list[tuple[str, Entry]] = []
    for kind, text in (("checkpoint", cfg.checkpoints), ("lora", cfg.loras), ("vae", cfg.vaes),
                       ("controlnet", cfg.controlnets), ("upscaler", cfg.upscalers),
                       ("text_encoder", cfg.text_encoders)):
        items += [(f"{kind}: {e.ref}", e) for e in parse_entries(text, kind)]
    if items:
        results = _download_many(items, shared, token)
        _report("Modelos", results)
        _warn_unsupported(cfg.ui, [r.detail for r in results if r.ok])
    else:
        say("Nada que descargar: las listas están vacías.")
    say(prewarm_status())


def _wait_port(port: int, proc: subprocess.Popen, timeout: float = 1800.0) -> bool:
    end = time.time() + timeout
    while time.time() < end and proc.poll() is None:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                return True
        except OSError:
            time.sleep(2)
    return False


def _has_checkpoint(shared: Path) -> bool:
    d = shared / "models" / "Stable-diffusion"
    return d.is_dir() and any(p.suffix.lower() in (".safetensors", ".ckpt") for p in d.iterdir())


def launch(cfg: Config) -> int:
    cfg.validate()
    spec = UIS[cfg.ui]
    ui_dir, venv, shared = _require_ui(cfg)
    zrok_token = get_key("ZROK_TOKEN", "zrok token", required=True) if cfg.use_zrok else ""
    wait_prewarm()
    uv = shutil.which("uv")
    if uv:
        dep = ins.ensure_reactor_deps(uv, ins.venv_python(venv), ui_dir)
        if dep:
            _report("Dependencias de extensiones", [dep])
    _repair(shared, _civitai_key())
    if not _has_checkpoint(shared):
        say("\n! No hay ningún checkpoint en models/Stable-diffusion. La UI abrirá pero NO podrá generar "
            "(y reForge muestra un FileNotFoundError). Descarga uno en la celda 5.")
    env = ins.ui_env()
    env.update({"COMMANDLINE_ARGS": ins.build_commandline(spec, cfg), "VIRTUAL_ENV": str(venv),
                "PATH": f"{venv / 'bin'}{os.pathsep}{os.environ['PATH']}",
                "PYTHONUNBUFFERED": "1", "GIT_TERMINAL_PROMPT": "0"})
    if cfg.torch_command:
        env["TORCH_COMMAND"] = cfg.torch_command
    if cfg.gradio_auth:
        register_secret(cfg.gradio_auth.split(":", 1)[1])

    sync = None
    if cfg.outputs_sync_dir:
        sync = OutputSync(ui_dir / "outputs", Path(cfg.outputs_sync_dir))
        sync.start()
        say(f"Copiando las imágenes generadas a {cfg.outputs_sync_dir} (cada 20 s).")

    say("\nLanzando WebUI...\n")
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
        if sync:
            sync.stop()
            say(f"Copia a Drive finalizada ({sync.copied} archivos copiados).")


def run(cfg: Config) -> int:
    """Todo seguido (uso por CLI). En el notebook se usan las etapas por separado."""
    prepare_tools(cfg)
    install_ui(cfg)
    install_extensions(cfg)
    install_embeddings(cfg)
    download_models(cfg)
    return launch(cfg)
