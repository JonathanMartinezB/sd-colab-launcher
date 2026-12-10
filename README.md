# sd-colab-launcher

Lanzador de Stable Diffusion WebUI para Google Colab (inspirado en [gutris1/segsmaker](https://github.com/gutris1/segsmaker)).
Elige la UI, instala extensiones y embeddings, descarga modelos de Civitai con tu API key y expone la UI por **zrok**.

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/JonathanMartinezB/sd-colab-launcher/blob/main/notebooks/SD_Colab_Launcher.ipynb)

> Sustituye `YOUR_USER` (badge y `REPO_URL` de la celda 1) por tu usuario de GitHub.

## Uso
1. Sube este repo a GitHub (rama `main`).
2. Abre `notebooks/SD_Colab_Launcher.ipynb` en Colab con runtime **GPU**.
3. Ejecuta las celdas 1 → 2 → 3. Las keys se piden con prompt oculto, o se leen de **Secretos de Colab**
   (`CIVITAI_API_KEY`, `ZROK_TOKEN`). Se guardan en `/content/.sdcolab_keys.json` (0600) mientras dure el runtime.
4. Para cambiar de UI: celda 2 → otra opción → celda 3. Cada UI tiene su carpeta y su venv; **modelos, LoRAs, VAEs, embeddings, ControlNet y upscalers son compartidos** (symlinks a `/content/sd/shared`).

Keys: Civitai → https://civitai.com/user/account · zrok → `zrok invite` / panel de zrok.io, luego el token de `zrok enable`.

## UIs
| clave | repo | rama | python |
|---|---|---|---|
| `a1111` | AUTOMATIC1111/stable-diffusion-webui | por defecto | 3.10 |
| `reforge` | Panchovix/stable-diffusion-webui-reForge | `main` | 3.10 (*) |
| `forge` | lllyasviel/stable-diffusion-webui-forge | por defecto | 3.10 (*) |
| `classic` | Haoming02/sd-webui-forge-classic | `classic` | 3.11 (*) |
| `neo` | Haoming02/sd-webui-forge-classic | `neo` | 3.13 |

"Lo último": `REF` vacío = punta de la rama; también acepta tag o commit. (*) = suposición, ver abajo.

## Incluido
- Extensiones por defecto: ReActor, ADetailer, TagComplete, Civitai Browser+, Ultimate SD Upscale, ControlNet (solo a1111). Opcionales: Tiled Diffusion, Regional Prompter, y URLs extra.
- Latent Modifier: en la familia Forge está como `extensions-builtin/sd_forge_latent_modifier`; el lanzador **comprueba** que exista tras clonar y te lo dice.
- Embeddings (SD 1.5): EasyNegative, badhandv4, FastNegativeV2, DeepNegativeV1.
- Descargas: `[tipo::]URL_o_ID[|nombre.ext]`. Civitai se clasifica solo por su tipo (checkpoint/LoRA/VAE/embedding...).

## Estado real (honesto)
Verificado aquí: sintaxis de todos los módulos y del notebook, y 7 tests de lógica pura (`python -m unittest discover -s tests`).
**No ejecutado en Colab.** Nada de la instalación real (torch, extensiones, zrok) está probado.

## Suposiciones / desconocido
- Python por UI: documentado solo para `neo` (3.13). `a1111` 3.10 es lo habitual; `reforge`, `forge` y `classic` son suposición.
- `setuptools==69.5.1` en los venv 3.10: workaround conocido para `pkg_resources`; no verificado.
- Flags de `classic` y `neo` más allá de `--uv`/`--api` no verificados (por eso no llevan `--no-download-sd-model`).
- `neo` instala su propio torch (su README cita cu130). Si el driver de Colab no lo soporta → campo `TORCH_COMMAND`.
- Latent Modifier en reForge `main`: no confirmado; si falta, el lanzador avisa y puedes poner su repo en `EXTRA_EXTENSION_URLS`.
- zrok: se baja la última release de GitHub (asset `linux`+`amd64`.tar.gz); comandos `enable --headless` / `share public --headless`. Si la API de GitHub falla, fija `ZROK_VERSION`.
- ReActor: el modelo `inswapper_128.onnx` no se descarga aquí (URL no verificada). Si ReActor lo pide, añádelo con `DOWNLOADS`.
- Embeddings: IDs de EasyNegative/badhandv4/FastNegativeV2 verificados contra metadatos de Civitai; DeepNegativeV1 (5637) tiene una sola fuente.

## Seguridad
La URL de zrok es pública: usa `GRADIO_AUTH`. Los secretos se enmascaran en logs; no se imprimen.
