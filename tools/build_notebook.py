"""Genera notebooks/SD_Colab_Launcher.ipynb. Ejecutar: python tools/build_notebook.py"""
import json
from pathlib import Path

C1 = '''#@title 1 · Descargar el lanzador { display-mode: "form" }
REPO_URL = "https://github.com/JonathanMartinezB/sd-colab-launcher"  #@param {type:"string"}
BRANCH = "main"  #@param {type:"string"}

import os, re, subprocess, sys
REPO_URL = REPO_URL.strip().rstrip("/")
if not re.fullmatch(r"https://github\\.com/[\\w.-]+/[\\w.-]+", REPO_URL):
    raise SystemExit(f"REPO_URL inválida: {REPO_URL!r}. Formato: https://github.com/USUARIO/REPO")
LAUNCHER_DIR = "/content/sd-colab-launcher"
if os.path.isdir(LAUNCHER_DIR):
    subprocess.run(["git", "-C", LAUNCHER_DIR, "pull", "--ff-only"], check=False)
else:
    subprocess.run(["git", "clone", "--depth", "1", "--branch", BRANCH, REPO_URL, LAUNCHER_DIR], check=True)
if LAUNCHER_DIR not in sys.path:
    sys.path.insert(0, LAUNCHER_DIR)

from sdcolab import Config, prepare_tools
CFG = Config()   # configuración compartida por todas las celdas
print("Lanzador listo. Instalando herramientas (uv, aria2, zrok) en paralelo...")
prepare_tools(CFG)
'''

C2 = '''#@title 2 · Keys { display-mode: "form" }
#@markdown Pega aquí tus keys **una sola vez**. Alternativa más segura: Secretos de Colab (🔑) con los nombres `CIVITAI_API_KEY` y `ZROK_TOKEN`.
#@markdown ⚠️ Lo que escribas queda guardado en el notebook: **borra los campos antes de guardar o compartir una copia**.
CIVITAI_API_KEY = ""  #@param {type:"string"}
ZROK_TOKEN = ""  #@param {type:"string"}
#@markdown Civitai: civitai.com/user/account → *Add API Key* · zrok: el token de `zrok enable`.

from sdcolab import set_keys
set_keys(civitai=CIVITAI_API_KEY, zrok=ZROK_TOKEN)
'''

C3 = '''#@title 3 · Instalar WebUI { display-mode: "form" }
UI = "reforge"  #@param ["a1111", "reforge", "forge", "classic", "neo"]
#@markdown Krea 2, Moss-Image, Anima, Z-Image(-Turbo), Qwen-Image, Flux.2-Klein... → elige **neo** (solo Neo los documenta).
REF = ""  #@param {type:"string"}
#@markdown `REF`: rama, tag o commit. Vacío = lo último.
PYTHON_VERSION = ""  #@param {type:"string"}
#@markdown Vacío = usa la versión que la propia UI declara probada. Ej.: `3.12`.
TORCH_COMMAND = ""  #@param {type:"string"}
#@markdown Vacío = lo decide la UI. Úsalo solo si falla la instalación de torch.
EXTRA_PIP = ""  #@param {type:"string"}
#@markdown Paquetes pip extra para el venv, separados por espacio.
UPDATE_IF_INSTALLED = True  #@param {type:"boolean"}
PREWARM = True  #@param {type:"boolean"}
SAVE_OUTPUTS_TO_DRIVE = False  #@param {type:"boolean"}
#@markdown `SAVE_OUTPUTS_TO_DRIVE`: guarda `outputs/` en tu Drive (`MyDrive/sd-outputs/<ui>`). Pide autorizar el acceso.
#@markdown `PREWARM`: instala torch y dependencias **en segundo plano** mientras sigues con las celdas 4-6.

from sdcolab import install_ui
CFG.ui, CFG.ref, CFG.python = UI, REF.strip(), PYTHON_VERSION.strip()
CFG.torch_command, CFG.extra_pip, CFG.update = TORCH_COMMAND.strip(), EXTRA_PIP.strip(), UPDATE_IF_INSTALLED
CFG.prewarm = PREWARM
CFG.drive_outputs = SAVE_OUTPUTS_TO_DRIVE
install_ui(CFG)
'''

C4 = '''#@title 4 · Extensiones
REACTOR = True  #@param {type:"boolean"}
DYNAMIC_PROMPTS = True  #@param {type:"boolean"}
ADETAILER = True  #@param {type:"boolean"}
TAGCOMPLETE = True  #@param {type:"boolean"}
CIVITAI_BROWSER = True  #@param {type:"boolean"}
ULTIMATE_UPSCALE = True  #@param {type:"boolean"}
CONTROLNET = True  #@param {type:"boolean"}
TILED_DIFFUSION = False  #@param {type:"boolean"}
REGIONAL_PROMPTER = False  #@param {type:"boolean"}
INFINITE_IMAGE_BROWSING = True  #@param {type:"boolean"}
FORGE_NEO_THEME = False  #@param {type:"boolean"}
LOBE_THEME_NEO = False  #@param {type:"boolean"}
ADAPTIVE_UI = True  #@param {type:"boolean"}
ADAPTIVE_LAYOUT = True  #@param {type:"boolean"}
#@markdown `ADAPTIVE_LAYOUT`: columna de resultados ancha + divisor arrastrable. **Desmárcalo si usas Lobe Theme** (trae su propio layout).
GRADIO_THEME = ""  #@param {type:"string"}
#@markdown `GRADIO_THEME`: tema de la galería de Gradio (`usuario/tema`, p. ej. `gradio/soft`). Solo colores. Vacío = no tocar.
GALLERY_HEIGHT = "80vh"  #@param {type:"string"}
#@markdown `GALLERY_HEIGHT`: opción nativa de Forge (CSS válido: `80vh`, `900px`). Vacío = no tocar.
# ADAPTIVE_UI: galería de salida grande y adaptable (CSS/JS local, sin verificar en cada build).
# ControlNet solo se instala en a1111 (Forge/reForge lo traen integrado).
# Latent Modifier NO se instala: viene integrado en reForge (acordeón 'Classic UNet Tweaks') y en Forge.
# Regional Prompter solo se instala en a1111 (falla en reForge).

# Extensiones extra: una por línea. Vale la URL sola o "!git clone URL".
EXTRA_EXTENSIONS = """
# !git clone https://github.com/usuario/mi-extension
"""

from sdcolab import install_extensions
_on = {"reactor": REACTOR, "dynamic_prompts": DYNAMIC_PROMPTS, "adetailer": ADETAILER,
       "tagcomplete": TAGCOMPLETE, "civitai_browser": CIVITAI_BROWSER, "ultimate_upscale": ULTIMATE_UPSCALE,
       "controlnet": CONTROLNET, "tiled_diffusion": TILED_DIFFUSION, "regional_prompter": REGIONAL_PROMPTER,
       "infinite_image_browsing": INFINITE_IMAGE_BROWSING, "lobe_theme_neo": LOBE_THEME_NEO,
       "forge_neo_theme": FORGE_NEO_THEME}
CFG.extensions = tuple(k for k, v in _on.items() if v)
CFG.extra_extensions = EXTRA_EXTENSIONS
CFG.adaptive_ui, CFG.gallery_height = ADAPTIVE_UI, GALLERY_HEIGHT.strip()
CFG.adaptive_layout, CFG.gradio_theme = ADAPTIVE_LAYOUT, GRADIO_THEME.strip()
install_extensions(CFG)
'''

C4B = '''#@title 4b · Tags y wildcards { display-mode: "form" }
#@markdown **Lista de tags** (CSV `tag,tipo,conteo[,alias]`) → TagComplete, como archivo **principal**.
TAGS_CSV_URL = "https://files.catbox.moe/xx6vpd.csv"  #@param {type:"string"}
TAGS_CSV_NAME = ""  #@param {type:"string"}
#@markdown `TAGS_CSV_NAME`: nombre del archivo en `tags/` (vacío = el de la URL).
#@markdown **Wildcards** (.zip con .txt) → se extraen en `extensions/sd-dynamic-prompts/wildcards`.
WILDCARDS_ZIP_URL = "https://drive.google.com/file/d/1LEOe4cOu00Z7vkZfXrMn99AroK6PhBpU/view?usp=drive_link"  #@param {type:"string"}
#@markdown Si es de Google Drive, debe estar compartido como *Cualquier persona con el enlace*.

from sdcolab import install_content
CFG.tags_csv_url, CFG.tags_csv_name = TAGS_CSV_URL.strip(), TAGS_CSV_NAME.strip()
CFG.wildcards_zip_url = WILDCARDS_ZIP_URL.strip()
install_content(CFG)
'''

C5 = '''#@title 5 · Modelos (una URL o ID por línea; Civitai: URL de la página o ID de VERSIÓN)
# IMPORTANTE: pon al menos UN checkpoint o la UI abrirá pero no podrá generar.
# Ejemplos:
#   https://civitai.com/models/12345?modelVersionId=67890
#   67890
#   https://huggingface.co/usuario/repo/resolve/main/modelo.safetensors|nombre.safetensors
CHECKPOINTS = """

"""
LORAS = """

"""
VAES = """

"""
CONTROLNETS = """

"""
UPSCALERS = """

"""
# Modelos nuevos (Krea 2, Z-Image, Qwen-Image...) suelen traer el codificador de texto aparte:
TEXT_ENCODERS = """

"""

from sdcolab import download_models
CFG.checkpoints, CFG.loras, CFG.vaes = CHECKPOINTS, LORAS, VAES
CFG.controlnets, CFG.upscalers = CONTROLNETS, UPSCALERS
CFG.text_encoders = TEXT_ENCODERS
download_models(CFG)
'''

C6 = '''#@title 6 · Embeddings
PREINSTALL_EMBEDDINGS = True  #@param {type:"boolean"}
#@markdown Incluye EasyNegative, badhandv4, FastNegativeV2 y DeepNegativeV1 (SD 1.5).

# Embeddings extra: una URL o ID de versión de Civitai por línea.
EXTRA_EMBEDDINGS = """

"""

from sdcolab import install_embeddings
CFG.preinstall_embeddings, CFG.embeddings = PREINSTALL_EMBEDDINGS, EXTRA_EMBEDDINGS
install_embeddings(CFG)
'''

C7 = '''#@title 7 · Lanzar { display-mode: "form" }
USE_ZROK = True  #@param {type:"boolean"}
GRADIO_AUTH = ""  #@param {type:"string"}
#@markdown `GRADIO_AUTH` = `usuario:clave`. Muy recomendado: la URL de zrok es pública.
PORT = 7860  #@param {type:"integer"}
SAVE_OUTPUTS_TO_DRIVE = False  #@param {type:"boolean"}
DRIVE_FOLDER = "sd-outputs"  #@param {type:"string"}
#@markdown Con `SAVE_OUTPUTS_TO_DRIVE` las imágenes se copian a *Mi unidad/DRIVE_FOLDER* cada 20 s (el disco de Colab se borra al cerrar). Pedirá permiso para montar Drive.
EXTRA_ARGS = ""  #@param {type:"string"}
ZROK_VERSION = ""  #@param {type:"string"}

from sdcolab import launch
if SAVE_OUTPUTS_TO_DRIVE:
    from google.colab import drive
    drive.mount("/content/drive")
    CFG.outputs_sync_dir = "/content/drive/MyDrive/" + DRIVE_FOLDER.strip().strip("/")
else:
    CFG.outputs_sync_dir = ""
CFG.use_zrok, CFG.gradio_auth, CFG.port = USE_ZROK, GRADIO_AUTH.strip(), int(PORT)
CFG.extra_args, CFG.zrok_version = EXTRA_ARGS.strip(), ZROK_VERSION.strip()
launch(CFG)
'''

C8 = '''#@title (Opcional) Borrar las keys guardadas { display-mode: "form" }
from sdcolab import forget_keys
forget_keys()
'''


C9 = '''#@title (Opcional) Descargar todas las imágenes generadas (zip) { display-mode: "form" }
#@markdown Ejecútala con la celda 7 **detenida** (Colab ejecuta una celda a la vez).
from sdcolab import download_outputs_zip
download_outputs_zip(CFG)
'''


def md(t):
    return {"cell_type": "markdown", "metadata": {}, "source": t.splitlines(True)}


def code(t, form=True):
    return {"cell_type": "code", "metadata": {"cellView": "form"} if form else {},
            "execution_count": None, "outputs": [], "source": t.splitlines(True)}


nb = {
    "cells": [
        md("# Stable Diffusion · Colab Launcher\nRuntime con **GPU**. Ejecuta en orden: 1 → 2 → 3 → 4/5/6 → 7.\n"
           "Las celdas 4, 5 y 6 se pueden repetir cuando quieras añadir cosas (mientras la 7 no esté corriendo).\nAl terminar la celda 3, torch y las dependencias se instalan en segundo plano; la celda 7 espera a que acaben."),
        code(C1), code(C2), code(C3), code(C4, False), code(C4B), code(C5, False), code(C6, False), code(C7), code(C8), code(C9),
    ],
    "metadata": {"accelerator": "GPU", "colab": {"gpuType": "T4", "provenance": []},
                 "kernelspec": {"display_name": "Python 3", "name": "python3"},
                 "language_info": {"name": "python"}},
    "nbformat": 4, "nbformat_minor": 0,
}
out = Path(__file__).resolve().parents[1] / "notebooks" / "SD_Colab_Launcher.ipynb"
out.write_text(json.dumps(nb, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
print("escrito", out)
