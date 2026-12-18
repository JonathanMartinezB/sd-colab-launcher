from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from .config import EMBEDDINGS, EXTENSIONS, FORGE_FAMILY, SHARED_SUBDIRS, UI_EXTRA_LINKS, Config, UISpec
from .downloader import Entry, download_entry
from .util import CommandError, brief, run, say

_SHA = re.compile(r"^[0-9a-f]{7,40}$")
_URL = re.compile(r"https?://[^\s'\"]+")
_TESTED = re.compile(r"tested with (3\.\d{1,2})")


def parse_extension_lines(text: str) -> tuple[list[str], list[str]]:
    """Acepta 'URL', 'git clone URL' o '!git clone URL'. -> (urls, líneas ignoradas)."""
    urls: list[str] = []
    bad: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        m = _URL.search(line)
        (urls if m else bad).append(m.group(0) if m else raw)
    return urls, bad


def uv_env() -> dict[str, str]:
    """Entorno sin UV_SYSTEM_PYTHON (Colab lo define y haría que uv toque el Python del sistema)."""
    env = dict(os.environ)
    env.pop("UV_SYSTEM_PYTHON", None)
    env["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"
    return env


def ui_env() -> dict[str, str]:
    """Entorno limpio para el proceso de la WebUI (corre en su propio venv, sin los extras del kernel de Colab).

    - MPLBACKEND: Colab lo fija a matplotlib_inline, que el venv no tiene -> matplotlib falla al importar.
    - PYTHONPATH: evita que paquetes del kernel se cuelen en el venv.
    """
    env = uv_env()
    env["MPLBACKEND"] = "agg"
    env.pop("PYTHONPATH", None)
    return env


def detect_python(ui_dir: Path) -> str:
    """Versión que la propia UI dice haber probado (busca 'tested with 3.xx' en launch_utils)."""
    f = ui_dir / "modules" / "launch_utils.py"
    try:
        m = _TESTED.search(f.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return ""
    return m.group(1) if m else ""


@dataclass
class Result:
    label: str
    ok: bool
    detail: str = ""


def is_sha(ref: str) -> bool:
    return bool(_SHA.match(ref))


def repo_name(url: str) -> str:
    return url.rstrip("/").removesuffix(".git").rsplit("/", 1)[-1]


def build_commandline(spec: UISpec, cfg: Config) -> str:
    import shlex
    parts = list(spec.flags) + ["--port", str(cfg.port)]
    if cfg.gradio_auth:
        parts += ["--gradio-auth", cfg.gradio_auth]
    s = " ".join(shlex.quote(p) for p in parts)
    extra = [t for t in shlex.split(cfg.extra_args) if t not in spec.flags]  # quita flags booleanos repetidos
    return " ".join([s, *(shlex.quote(t) for t in extra)]).strip()


def check_gpu() -> str:
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
                             capture_output=True, text=True, timeout=20, check=True).stdout.strip()
    except (OSError, subprocess.SubprocessError) as exc:
        raise SystemExit("No hay GPU NVIDIA visible. Colab: Entorno de ejecución > Cambiar tipo > GPU.") from exc
    if not out:
        raise SystemExit("nvidia-smi no listó ninguna GPU.")
    return out


def ensure_tools() -> str:
    """Devuelve la ruta de uv. Instala aria2 y uv si faltan."""
    if not shutil.which("git"):
        run(["apt-get", "install", "-y", "-qq", "git"])
    if not shutil.which("aria2c"):
        try:
            run(["apt-get", "install", "-y", "-qq", "aria2"], quiet=True)
        except CommandError:
            say("! aria2 no se pudo instalar; uso curl (más lento).")
    if not shutil.which("uv"):
        run([sys.executable, "-m", "pip", "install", "-q", "uv"], quiet=True)
    uv = shutil.which("uv")
    if not uv:
        raise SystemExit("uv no quedó en PATH tras instalarlo.")
    return uv


def clone_ui(spec: UISpec, ref: str, dest: Path, update: bool) -> None:
    branch = ref or spec.branch
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    if (dest / ".git").is_dir():
        if update and not (branch and is_sha(branch)):
            if run(["git", "-C", str(dest), "pull", "--ff-only"], env=env, check=False) != 0:
                say("! git pull falló (cambios locales o rama distinta); sigo con lo que hay.")
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    if branch and is_sha(branch):
        run(["git", "clone", spec.repo, str(dest)], env=env)
        run(["git", "-C", str(dest), "checkout", branch], env=env)
        return
    cmd = ["git", "clone", "--depth", "1"]
    if branch:
        cmd += ["--branch", branch]
    run(cmd + [spec.repo, str(dest)], env=env)


def venv_python(venv: Path) -> Path:
    return venv / "bin" / "python"


def make_venv(spec: UISpec, venv: Path, uv: str, pyver: str) -> Path:
    py = venv_python(venv)
    if py.exists():
        have = subprocess.run([str(py), "-c", "import sys;print('%d.%d' % sys.version_info[:2])"],
                              capture_output=True, text=True).stdout.strip()
        if have == pyver:
            return py
        shutil.rmtree(venv)
    env = uv_env()
    run([uv, "venv", str(venv), "--python", pyver, "--seed"], env=env)
    if spec.setuptools_pin and pyver == "3.10":
        run([uv, "pip", "install", "--python", str(py), f"setuptools=={spec.setuptools_pin}"], env=env, quiet=True)
    return py


def install_pip(uv: str, py: Path, packages: str) -> None:
    pkgs = packages.split()
    if pkgs:
        run([uv, "pip", "install", "--python", str(py), *pkgs], env=uv_env())


def link_shared(ui_dir: Path, shared: Path, ui_key: str = "") -> None:
    links = [(rel, rel) for rel in SHARED_SUBDIRS.values()]            # (carpeta compartida, ruta en la UI)
    links += [(SHARED_SUBDIRS[k], rel) for k, rel in UI_EXTRA_LINKS.get(ui_key, {}).items()]
    for shared_rel, ui_rel in links:
        target_shared = shared / shared_rel
        target_shared.mkdir(parents=True, exist_ok=True)
        link = ui_dir / ui_rel
        if link.is_symlink():
            if link.resolve() == target_shared.resolve():
                continue
            link.unlink()
        elif link.is_dir():
            for child in link.iterdir():
                dst = target_shared / child.name
                if dst.exists():
                    continue
                shutil.move(str(child), str(dst))
            shutil.rmtree(link)
        elif link.exists():
            raise RuntimeError(f"{link} existe y no es carpeta")
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(target_shared, target_is_directory=True)


def install_adaptive_ui(ui_dir: Path, layout: bool = True) -> Result:
    """Copia la extensión local colab-adaptive-ui. layout=False quita las reglas de columnas/altura/divisor."""
    src = Path(__file__).parent / "assets" / "colab-adaptive-ui"
    dst = ui_dir / "extensions" / "colab-adaptive-ui"
    try:
        shutil.copytree(src, dst, dirs_exist_ok=True)
        css = (dst / "style.css").read_text(encoding="utf-8")
        if not layout:
            css = re.sub(r"/\* @layout-start \*/.*?/\* @layout-end \*/\n?", "", css, flags=re.S)
        else:
            css = css.replace("/* @layout-start */\n", "").replace("/* @layout-end */\n", "")
        (dst / "style.css").write_text(css, encoding="utf-8")
        (dst / "javascript" / "cad_config.js").write_text(
            f"window.CAD_CONFIG = {json.dumps({'layout': layout})};\n", encoding="utf-8")
    except OSError as exc:
        return Result("adaptive_ui", False, f"no pude copiar la extensión: {exc}")
    mode = "layout completo (columnas, altura, divisor)" if layout else "solo botones y tira (sin reglas de layout)"
    return Result("adaptive_ui", True, f"{mode}; CSS/JS sin verificar en tu build")


def install_extensions(ui_dir: Path, ui_key: str, names: tuple[str, ...],
                       extra_urls: tuple[str, ...], update: bool) -> list[Result]:
    jobs: list[tuple[str, str]] = []
    results: list[Result] = []
    for n in names:
        spec = EXTENSIONS[n]
        if spec.only_for and ui_key not in spec.only_for:
            results.append(Result(n, True, f"omitida: solo para {', '.join(spec.only_for)}"))
            continue
        jobs.append((n, spec.url_for(ui_key)))
    jobs += [(repo_name(u), u) for u in extra_urls if u.strip()]
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    for label, url in jobs:
        dest = ui_dir / "extensions" / repo_name(url)
        try:
            if (dest / ".git").is_dir():
                if update:
                    run(["git", "-C", str(dest), "pull", "--ff-only"], env=env, check=False, quiet=True)
                results.append(Result(label, True, "ya instalada"))
            else:
                run(["git", "clone", "--depth", "1", url, str(dest)], env=env, quiet=True)
                results.append(Result(label, True, "clonada"))
        except CommandError as exc:
            results.append(Result(label, False, brief(exc)))
    return results


def check_builtin_latent(ui_dir: Path, ui_key: str) -> Result:
    """Latent Modifier no se instala: reForge (README actual) y Forge lo traen integrado."""
    if ui_key not in FORGE_FAMILY:
        return Result("latent_modifier", False, "solo existe en la familia Forge; no aplica a a1111")
    eb = ui_dir / "extensions-builtin"
    hit: Path | None = None
    if eb.is_dir():
        hit = next((p for p in eb.iterdir()
                    if any(k in p.name.lower() for k in ("latent_modifier", "latentmodifier", "unet_tweaks"))), None)
        if hit is None:
            for i, f in enumerate(eb.rglob("*.py")):
                if i > 600:
                    break
                try:
                    txt = f.read_text(encoding="utf-8", errors="ignore").lower()
                except OSError:
                    continue
                if "latentmodifier" in txt or "latent modifier" in txt or "latent_modifier" in txt:
                    hit = f
                    break
    if hit:
        return Result("latent_modifier", True, f"integrada en este build ({hit.relative_to(ui_dir)})")
    if ui_key == "reforge":
        return Result("latent_modifier", False, "no la encontré en extensions-builtin; el README de reForge dice que viene "
                      "integrada en el acordeón 'Classic UNet Tweaks' (txt2img): compruébalo en la UI")
    return Result("latent_modifier", False, "no está integrada en este build")


def install_embeddings(shared: Path, token: str, preinstall: bool = True) -> list[Result]:
    out: list[Result] = []
    for e in (EMBEDDINGS if preinstall else ()):
        try:
            download_entry(Entry("embedding", str(e.civitai_version_id)), shared, token)
            out.append(Result(e.name, True, e.note))
        except Exception as exc:  # un embedding caído no bloquea el resto
            out.append(Result(e.name, False, brief(exc)))
    return out


# requirements.txt de ReActor: onnx==1.16.1, insightface==0.7.3 (+ albumentations==1.4.3, opencv-python>=4.7.0.72)
_REACTOR_ONNX, _REACTOR_INSIGHTFACE = "1.16.1", "0.7.3"


def _reactor_state(py: Path) -> dict:
    code = ("import importlib.metadata as m, json\n"
            "def v(n):\n"
            "    try:\n        return m.version(n)\n"
            "    except Exception:\n        return ''\n"
            "r = {'onnx': v('onnx'), 'insightface': v('insightface'), 'onnx_import': False}\n"
            "try:\n    import onnx\n    r['onnx_import'] = True\n"
            "except Exception as e:\n    r['err'] = str(e)[:200]\n"
            "print(json.dumps(r))")
    out = subprocess.run([str(py), "-c", code], capture_output=True, text=True)
    try:
        return json.loads(out.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"err": out.stderr[-200:]}


def _reactor_ok(st: dict) -> bool:
    return (st.get("onnx") == _REACTOR_ONNX and st.get("insightface") == _REACTOR_INSIGHTFACE
            and bool(st.get("onnx_import")))


def ensure_reactor_deps(uv: str, py: Path, ui_dir: Path) -> Result | None:
    """Deja onnx/insightface en las versiones EXACTAS que pide ReActor, sin pasar por el resolver de pip
    (la UI fija protobuf==3.20.0 y choca con onnx>=1.17). Así el install.py de ReActor no intenta reinstalar."""
    if not (ui_dir / "extensions" / "sd-webui-reactor").is_dir():
        return None
    st = _reactor_state(py)
    if _reactor_ok(st):
        return Result("reactor deps", True, f"onnx {_REACTOR_ONNX} + insightface {_REACTOR_INSIGHTFACE} ya instalados")
    env = uv_env()
    base = [uv, "pip", "install", "--python", str(py)]
    try:
        run([*base, "cython", "wheel", "setuptools"], env=env, quiet=True)
        run([*base, "--no-deps", f"onnx=={_REACTOR_ONNX}"], env=env, quiet=True)
        run([*base, "--no-build-isolation", f"insightface=={_REACTOR_INSIGHTFACE}"], env=env, quiet=True)
    except CommandError as exc:
        return Result("reactor deps", False, f"fallo instalando onnx/insightface: {brief(exc)}")
    st = _reactor_state(py)
    if st.get("onnx") == _REACTOR_ONNX and not st.get("onnx_import"):
        try:  # el README de ReActor recomienda protobuf 3.20.3 para este error
            run([*base, "--no-deps", "protobuf==3.20.3"], env=env, quiet=True)
        except CommandError as exc:
            return Result("reactor deps", False, f"onnx no importa ({st.get('err', '')}) y protobuf 3.20.3 falló: {brief(exc)}")
        st = _reactor_state(py)
    if _reactor_ok(st):
        return Result("reactor deps", True, f"onnx {_REACTOR_ONNX} + insightface {_REACTOR_INSIGHTFACE} instalados")
    return Result("reactor deps", False, f"estado final: {st}")


def apply_gallery_settings(ui_dir: Path, height: str) -> Result:
    """Escribe 'gallery_height' (Settings > User interface > Gallery height de Forge) en config.json.
    Respeta un valor que ya hayas puesto tú. Hay que hacerlo con la UI parada (si no, la UI lo sobrescribe)."""
    f = ui_dir / "config.json"
    data: dict = {}
    if f.is_file():
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return Result("gallery_height", False, "config.json ilegible; no lo toco")
    current = data.get("gallery_height")
    if current:
        return Result("gallery_height", True, f"ya tenías '{current}'; lo respeto")
    data["gallery_height"] = height
    try:
        f.write_text(json.dumps(data, indent=4, ensure_ascii=False), encoding="utf-8")
    except OSError as exc:
        return Result("gallery_height", False, f"no pude escribir config.json: {exc}")
    return Result("gallery_height", True, f"'{height}' (opción nativa de Forge; si tu build no la tiene, se ignora)")


def link_outputs(ui_dir: Path, dest: Path) -> Result:
    """outputs/ de la UI -> carpeta destino (p. ej. Google Drive); mueve lo que ya hubiera."""
    link = ui_dir / "outputs"
    try:
        dest.mkdir(parents=True, exist_ok=True)
        if link.is_symlink():
            if link.resolve() == dest.resolve():
                return Result("outputs", True, f"ya enlazado -> {dest}")
            link.unlink()
        elif link.is_dir():
            for child in link.iterdir():
                if not (dest / child.name).exists():
                    shutil.move(str(child), str(dest / child.name))
            shutil.rmtree(link)
        link.symlink_to(dest, target_is_directory=True)
    except OSError as exc:
        return Result("outputs", False, str(exc))
    return Result("outputs", True, f"outputs/ -> {dest}")


def apply_theme_setting(ui_dir: Path, theme: str) -> Result:
    """Escribe 'gradio_theme' (Settings > User interface > Gradio theme) en config.json. Nombre tipo 'usuario/tema'
    de la galería de temas de Gradio; se descarga de Hugging Face al arrancar la UI."""
    f = ui_dir / "config.json"
    data: dict = {}
    if f.is_file():
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return Result("gradio_theme", False, "config.json ilegible; no lo toco")
    data["gradio_theme"] = theme
    try:
        f.write_text(json.dumps(data, indent=4, ensure_ascii=False), encoding="utf-8")
    except OSError as exc:
        return Result("gradio_theme", False, f"no pude escribir config.json: {exc}")
    return Result("gradio_theme", True, f"'{theme}' (si el nombre no existe, la UI vuelve al tema por defecto)")


def set_config_key(ui_dir: Path, key: str, value) -> str | None:
    """Escribe una clave en config.json (con la UI parada). Devuelve un mensaje de error o None."""
    f = ui_dir / "config.json"
    data: dict = {}
    if f.is_file():
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return "config.json ilegible; no lo toco"
    data[key] = value
    try:
        f.write_text(json.dumps(data, indent=4, ensure_ascii=False), encoding="utf-8")
    except OSError as exc:
        return f"no pude escribir config.json: {exc}"
    return None
