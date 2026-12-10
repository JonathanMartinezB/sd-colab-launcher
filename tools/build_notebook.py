"""Genera notebooks/SD_Colab_Launcher.ipynb. Ejecutar: python tools/build_notebook.py"""
import json
from pathlib import Path

CELL_SETUP = '''#@title 1 · Clonar el lanzador { display-mode: "form" }
REPO_URL = "https://github.com/JonathanMartinezB/sd-colab-launcher"  #@param {type:"string"}
BRANCH = "main"  #@param {type:"string"}

import os, subprocess, sys
if "YOUR_USER" in REPO_URL:
    raise SystemExit("Edita REPO_URL con la URL de TU repo (reemplaza YOUR_USER).")
LAUNCHER_DIR = "/content/sd-colab-launcher"
if os.path.isdir(LAUNCHER_DIR):
    subprocess.run(["git", "-C", LAUNCHER_DIR, "pull", "--ff-only"], check=False)
else:
    subprocess.run(["git", "clone", "--depth", "1", "--branch", BRANCH, REPO_URL, LAUNCHER_DIR], check=True)
if LAUNCHER_DIR not in sys.path:
    sys.path.insert(0, LAUNCHER_DIR)
print("Lanzador listo.")
'''

CELL_CONFIG = '''#@title 2 · Configuración { display-mode: "form" }
#@markdown ### Interfaz
UI = "reforge"  #@param ["a1111", "reforge", "forge", "classic", "neo"]
REF = ""  #@param {type:"string"}
#@markdown `REF` = rama, tag o commit. Vacío = lo último de la rama por defecto.
UPDATE_IF_INSTALLED = True  #@param {type:"boolean"}

#@markdown ### Extensiones
REACTOR = True  #@param {type:"boolean"}
ADETAILER = True  #@param {type:"boolean"}
TAGCOMPLETE = True  #@param {type:"boolean"}
CIVITAI_BROWSER = True  #@param {type:"boolean"}
ULTIMATE_UPSCALE = True  #@param {type:"boolean"}
TILED_DIFFUSION = False  #@param {type:"boolean"}
REGIONAL_PROMPTER = False  #@param {type:"boolean"}
CONTROLNET = True  #@param {type:"boolean"}
#@markdown ControlNet solo se instala en `a1111` (Forge/reForge lo traen integrado).
LATENT_MODIFIER = True  #@param {type:"boolean"}
#@markdown Latent Modifier: se comprueba que exista integrado (familia Forge).
EXTRA_EXTENSION_URLS = ""  #@param {type:"string"}
#@markdown URLs git separadas por coma.

#@markdown ### Modelos
PREINSTALL_EMBEDDINGS = True  #@param {type:"boolean"}
DOWNLOADS = """
# Una por línea:  [tipo::]URL_o_ID_de_version[|nombre.ext]
# tipos: checkpoint, lora, vae, embedding, controlnet, upscaler
# Civitai se clasifica solo. Un número suelto = ID de VERSIÓN de Civitai.
# https://civitai.com/models/XXXX?modelVersionId=YYYY
# lora::123456
# vae::https://huggingface.co/usuario/repo/resolve/main/vae.safetensors
"""

#@markdown ### Acceso
USE_ZROK = True  #@param {type:"boolean"}
GRADIO_AUTH = ""  #@param {type:"string"}
#@markdown `GRADIO_AUTH` = `usuario:clave`. Muy recomendado: la URL de zrok es pública.
PORT = 7860  #@param {type:"integer"}

#@markdown ### Avanzado
EXTRA_ARGS = ""  #@param {type:"string"}
TORCH_COMMAND = ""  #@param {type:"string"}
ZROK_VERSION = ""  #@param {type:"string"}

from sdcolab import Config
_ext = {"reactor": REACTOR, "adetailer": ADETAILER, "tagcomplete": TAGCOMPLETE,
        "civitai_browser": CIVITAI_BROWSER, "ultimate_upscale": ULTIMATE_UPSCALE,
        "tiled_diffusion": TILED_DIFFUSION, "regional_prompter": REGIONAL_PROMPTER,
        "controlnet": CONTROLNET}
CFG = Config(
    ui=UI, ref=REF.strip(), update=UPDATE_IF_INSTALLED,
    extensions=tuple(k for k, on in _ext.items() if on),
    latent_modifier=LATENT_MODIFIER,
    extra_extension_urls=tuple(u.strip() for u in EXTRA_EXTENSION_URLS.split(",") if u.strip()),
    preinstall_embeddings=PREINSTALL_EMBEDDINGS, downloads=DOWNLOADS,
    extra_args=EXTRA_ARGS.strip(), gradio_auth=GRADIO_AUTH.strip(), port=int(PORT),
    torch_command=TORCH_COMMAND.strip(), use_zrok=USE_ZROK, zrok_version=ZROK_VERSION.strip(),
)
CFG.validate()
print(f"OK: {CFG.ui} | extensiones: {', '.join(CFG.extensions) or '-'}")
'''

CELL_RUN = '''#@title 3 · Instalar y lanzar (pide las keys si no están guardadas) { display-mode: "form" }
#@markdown Keys: Secretos de Colab (`CIVITAI_API_KEY`, `ZROK_TOKEN`) o prompt oculto.
#@markdown Cambiar de UI = volver a la celda 2 y ejecutar esta otra vez.
from sdcolab import run
run(CFG)
'''

CELL_FORGET = '''#@title (Opcional) Borrar las keys guardadas { display-mode: "form" }
from sdcolab.keys import forget_keys
forget_keys()
'''


def md(text):
    return {"cell_type": "markdown", "metadata": {}, "source": text.splitlines(True)}


def code(text):
    return {"cell_type": "code", "metadata": {"cellView": "form"}, "execution_count": None,
            "outputs": [], "source": text.splitlines(True)}


nb = {
    "cells": [
        md("# Stable Diffusion · Colab Launcher\n"
           "Runtime con **GPU** → ejecuta las celdas 1, 2 y 3 en orden.\n"),
        code(CELL_SETUP), code(CELL_CONFIG), code(CELL_RUN), code(CELL_FORGET),
    ],
    "metadata": {
        "accelerator": "GPU",
        "colab": {"gpuType": "T4", "provenance": []},
        "kernelspec": {"display_name": "Python 3", "name": "python3"},
        "language_info": {"name": "python"},
    },
    "nbformat": 4, "nbformat_minor": 0,
}

out = Path(__file__).resolve().parents[1] / "notebooks" / "SD_Colab_Launcher.ipynb"
out.write_text(json.dumps(nb, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
print("escrito", out)
