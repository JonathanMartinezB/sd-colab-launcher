# sd-colab-launcher

Lanzador de Stable Diffusion WebUI para Google Colab (inspirado en [gutris1/segsmaker](https://github.com/gutris1/segsmaker)).
Elige la UI, instala extensiones y embeddings, descarga modelos de Civitai con tu API key y expone la UI por **zrok**.

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/JonathanMartinezB/sd-colab-launcher/blob/main/notebooks/SD_Colab_Launcher.ipynb)

> Cambia `YOUR_USER` (badge y `REPO_URL` de la celda 1). El repo debe ser **público** y el contenido debe quedar en la raíz (`notebooks/`, `sdcolab/`...).

## Celdas del notebook
| # | celda | qué hace |
|---|---|---|
| 1 | Descargar el lanzador | clona este repo en Colab |
| 2 | Keys | campos para la key de Civitai y el token de zrok (o Secretos de Colab) |
| 3 | Instalar WebUI | UI, rama/tag/commit, Python, torch opcional, pip extra |
| 4 | Extensiones | casillas + lista libre (`URL` o `!git clone URL`) |
| 5 | Modelos | listas separadas: checkpoints, LoRAs, VAEs, ControlNet, upscalers |
| 6 | Embeddings | 4 incluidos + lista libre |
| 7 | Lanzar | zrok, usuario:clave, puerto, argumentos extra |

Las celdas 4–6 se pueden repetir para añadir cosas. Cambiar de UI: celda 3 con otra opción y vuelve a 4–7.
Modelos, LoRAs, VAEs, embeddings, ControlNet y upscalers son **compartidos** entre UIs (symlinks a `/content/sd/shared`).

Listas de modelos: una entrada por línea: URL de página de Civitai, ID de **versión** de Civitai, o URL directa (`url|nombre.ext` para fijar el nombre).

## UIs
| clave | repo | rama | python |
|---|---|---|---|
| `a1111` | AUTOMATIC1111/stable-diffusion-webui | por defecto | 3.10 |
| `reforge` | Panchovix/stable-diffusion-webui-reForge | `main` | 3.12 |
| `forge` | lllyasviel/stable-diffusion-webui-forge | por defecto | 3.10 (*) |
| `classic` | Haoming02/sd-webui-forge-classic | `classic` | 3.11 (*) |
| `neo` | Haoming02/sd-webui-forge-classic | `neo` | 3.13 |

El Python se **autodetecta** leyendo el "tested with 3.xx" del `modules/launch_utils.py` de la UI clonada; si no lo encuentra, usa la tabla; y puedes forzarlo en la celda 3. (*) = valor de tabla sin verificar.

## Extensiones
ReActor (**Codeberg**: el repo salió de GitHub), Latent Modifier (reForge: repo `Panchovix/sd_forge_latent_modifier`; en Forge viene integrado), ADetailer, TagComplete, Civitai Browser+, Ultimate SD Upscale, ControlNet (solo a1111), Tiled Diffusion y Regional Prompter (opcionales).

## Archivos de requisitos
`requirements.txt` = dependencias del lanzador (solo `uv`; el resto es librería estándar). Cada UI instala las suyas en su venv. Para paquetes extra usa el campo *EXTRA_PIP* (celda 3).

## Estado real
Verificado aquí: sintaxis, 11 tests de lógica pura (`python -m unittest discover -s tests`) y la cadena de descarga + mensajes de error contra un servidor local.
**No ejecutado en Colab de principio a fin.** Corregido a partir de un log real de ejecución:
- reForge `main` exige Python 3.11–3.14 (probado en 3.12); con 3.10 fallaba al instalar torch. Ahora usa 3.12.
- ReActor ya no está en GitHub → URL de Codeberg.
- Latent Modifier ya no es built-in en reForge → se clona aparte.
- Los errores de descarga/clonado ahora muestran la causa real (antes solo el comando).
- Descargas de Civitai: aria2 con token y, si falla, curl con cabecera `Authorization`, más sondeo HTTP (401/403/404...).

## Suposiciones / desconocido
- Que torch resuelva en 3.12 para reForge: es la hipótesis más probable del fallo `torch==2.15.0` (esa versión no aparecía para Python 3.10), pero no está comprobado. Si falla, usa `TORCH_COMMAND`.
- Compatibilidad del driver de Colab con el índice CUDA que elija cada UI.
- Python y flags de `forge`/`classic`/`neo` más allá de lo documentado.
- Causa exacta del fallo previo de Civitai (aria2 rc=22): el log no la mostraba; la versión nueva la imprime.
- ReActor: el modelo `inswapper_128.onnx` no se descarga aquí (URL no verificada).
- Embeddings: IDs de EasyNegative/badhandv4/FastNegativeV2 verificados con metadatos de Civitai; DeepNegativeV1 (5637) con una sola fuente.

## Seguridad
La URL de zrok es pública: usa `usuario:clave`. Las keys escritas en la celda 2 quedan en el notebook: bórralas antes de guardar/compartir una copia. Los secretos se enmascaran en logs.
