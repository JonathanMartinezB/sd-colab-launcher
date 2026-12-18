# sd-colab-launcher

Lanzador de Stable Diffusion WebUI para Google Colab (inspirado en [gutris1/segsmaker](https://github.com/gutris1/segsmaker)).
Elige la UI, instala extensiones y embeddings, descarga modelos de Civitai con tu API key y expone la UI por **zrok**.

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/JonathanMartinezB/sd-colab-launcher/blob/main/notebooks/SD_Colab_Launcher.ipynb)

> El repo debe ser **público** y el contenido debe quedar en la raíz (`notebooks/`, `sdcolab/`...).

## Celdas del notebook
| # | celda | qué hace |
|---|---|---|
| 1 | Descargar el lanzador | clona este repo e instala uv, aria2 y zrok en paralelo |
| 2 | Keys | campos para la key de Civitai y el token de zrok (o Secretos de Colab) |
| 3 | Instalar WebUI | UI, rama/tag/commit, Python, torch opcional, pip extra. Al terminar, **torch y dependencias se instalan en segundo plano** |
| 4 | Extensiones | casillas + lista libre (`URL` o `!git clone URL`) |
| 5 | Modelos | listas separadas: checkpoints, LoRAs, VAEs, ControlNet, upscalers |
| 6 | Embeddings | 4 incluidos + lista libre |
| 7 | Lanzar | zrok, usuario:clave, puerto, argumentos extra |

Pon **al menos un checkpoint** en la celda 5. Las celdas 4–6 se pueden repetir para añadir cosas. Cambiar de UI: celda 3 con otra opción y vuelve a 4–7.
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

## Compatibilidad de modelos (según los README de cada UI)
| familia | Neo | reForge `main` |
|---|---|---|
| Z-Image / Z-Image-Turbo | ✔ documentado | no documentado |
| Krea 2 (Turbo / Raw) y Krea 2 Identity Edit | ✔ documentado | no documentado |
| Moss-Image (y Moss-Image-Edit) | ✔ documentado | no documentado |
| Anima 2B / 2.9B / 3.8B | ✔ documentado | no documentado |
| Qwen-Image(-2.1), Flux.2-Klein, Wan 2.2, Lumina-Image-2.0, Chroma1-HD | ✔ documentado | no documentado |
| SD 1.5 / SDXL | ✔ | ✔ |

El propio README de reForge recomienda **Forge Neo** para estas familias nuevas y solo documenta repos aparte para Hunyuan-DiT, PixArt-Sigma, SD3 y Stable Cascade. "No documentado" no prueba que falle, pero no hay respaldo: **usa `neo`**. El lanzador avisa si descargas algo con nombre de esas familias en otra UI.

Carpetas (compartidas): checkpoint/DiT → `models/Stable-diffusion`, codificador de texto → `models/text_encoder` (lista *TEXT_ENCODERS* de la celda 5), VAE → `models/VAE`. Para Krea 2, el README de la extensión `sd-forge-krea2` indica DiT + Qwen3-VL (text encoder) + VAE de Qwen-Image. Neo mueve `embeddings` a `models/embeddings`: se enlazan ambas rutas.
⚠️ Neo declara mínimos de 6 GB VRAM / 16 GB RAM (según copias de su README). Una T4 de Colab tiene VRAM de sobra, pero la RAM del plan gratis puede quedarse corta con modelos grandes (Krea 2 es de 12B): usa variantes fp8.

## Interfaz adaptable
La casilla *ADAPTIVE_UI* (celda 4) instala la extensión local `colab-adaptive-ui` (`sdcolab/assets/`) y *GALLERY_HEIGHT* escribe la opción nativa de Forge `gallery_height` (por defecto `80vh`) en `config.json`:
- **Una imagen grande a la vez**: al terminar de generar se abre la primera imagen del lote en vista previa grande; las demás quedan en una tira pequeña. Cambias con ◀ ▶, las flechas del teclado (cursor sobre la galería) o las miniaturas. Si vuelves a la rejilla, las miniaturas son pequeñas (varias columnas), no gigantes.
- **Barra bajo la galería**: ⬇ Descargar (imagen mostrada), ⬇ Todas (una a una; el navegador puede pedir permiso), ⛶ Pantalla completa, ↗ Abrir (en móvil, mantén pulsado para guardar).
- **Columna de resultados más ancha** y alto de pantalla para la galería; en móvil las columnas se apilan.
- **Outputs en Drive** (opcional, celda 3, *SAVE_OUTPUTS_TO_DRIVE*): `outputs/` → `MyDrive/sd-outputs/<ui>`.

Corrección de la versión anterior: la regla de "imagen grande" (`.preview img`) también agrandaba las miniaturas de la tira y las apilaba. Ahora solo afecta a la imagen principal y la tira se fija a 72 px.
Verificado: el JS contra una maqueta del DOM de Gradio 4.40 (22 comprobaciones en `tests/js/gallery.test.js` y `tests/js/splitter.test.js`; necesitan `npm i jsdom`). **No verificado**: el CSS ni los selectores reales de tu build (no hay navegador aquí). Si algo no cambia, clic derecho → Inspeccionar y pásame las clases.

## Tus tags y wildcards (celda 4b)
- **Lista de tags (CSV)**: se descarga, se valida (no HTML, filas, 2.ª columna numérica) y se copia a `extensions/a1111-sd-webui-tagcomplete/tags/`. Se pone como archivo **principal** escribiendo `tac_tagFile` en `config.json` (es la opción *Tag filename* de TagComplete). Se quita el BOM y se copian los colores por tipo de `danbooru` en `colors.json` para ese archivo. Formato esperado por TagComplete: `tag,tipo,conteo[,alias]`. Nunca pisa `danbooru.csv`/`e621.csv`.
- **Wildcards (.zip)**: se extraen en `extensions/sd-dynamic-prompts/wildcards` (TagComplete también los autocompleta). Extracción propia: rechaza rutas fuera de la carpeta (zip-slip), zips de más de 2 GB o 200 000 archivos, ignora `__MACOSX`/`.DS_Store`, normaliza rutas con `\` y aplana una carpeta envolvente `wildcards/`.
- **Google Drive**: se usa `gdown --fuzzy`; el archivo debe estar compartido como *Cualquier persona con el enlace*.
- Si falta TagComplete o Dynamic Prompts, se instalan solos. Dynamic Prompts: compatibilidad con Neo no garantizada por su autor; no lo mezcles con `stable-diffusion-webui-wildcards`.
- Verificado aquí con zips/CSV de prueba y un servidor local; **no** contra catbox ni Drive.

## Temas y layout
- **Divisor arrastrable** (con *ADAPTIVE_LAYOUT*): barra entre ajustes y resultados; arrastra para cambiar el ancho (doble clic: restablecer; se recuerda). La imagen grande usa `object-fit: contain`, así que se reescala sola al cambiar el ancho. Si los dos paneles no son hermanos en tu build, no toca nada.
- **Lobe Theme Neo** (`LeonWGal/lobe-theme-neo`, opcional): trae su propio *SplitView*, con el que mi CSS de galería puede pelearse (la imagen no se reescalaba). **Si lo usas, desmarca ADAPTIVE_LAYOUT** (quedan solo la barra de botones y la tira). Otros usuarios reportan fallos de layout del Lobe original en Neo y congelamientos de la UI (el autor de una variante lo dice).
- **Forge Neo Theme** (`eduardoabreu81/forge-neo-theme`, opcional): colores de acento, tarjetas planas, módulos activables. No cambia el layout, así que convive con ADAPTIVE_LAYOUT.
- **Tema nativo de Gradio** (*GRADIO_THEME*, p. ej. `gradio/soft`): solo colores; se descarga de Hugging Face al arrancar. Mismo ajuste que *Settings → User interface → Gradio theme*. Los nombres de la galería de Gradio no los he verificado uno a uno.
- Tampoco he verificado Cozy-Nest (Nevysha) en Neo.

Extensiones relacionadas:
- **Infinite Image Browsing** (por defecto): explorador de imágenes con descarga por lotes. En Neo se usa el fork `Dusky-dev/infinite-image-browsing-xl` (declara pruebas en Neo; instala `pillow-jxl-plugin`).
- **sd-civitai-browser-neo** en Neo (solo Gradio 4) en lugar de Civitai Browser+.
- **Lobe Theme Neo** (opcional, solo Neo): tema adaptado a Gradio 4. Tercero, sin verificar aquí; el Lobe original tiene fallos de layout en Neo según otros usuarios.

## Extensiones
ReActor (**Codeberg**: el repo salió de GitHub), ADetailer, TagComplete, Civitai Browser+, Ultimate SD Upscale, ControlNet (solo a1111), Tiled Diffusion y Regional Prompter (opcionales).

## Velocidad
- Herramientas (uv, aria2, zrok) en paralelo en la celda 1.
- Torch y requirements se instalan en segundo plano desde la celda 3 (`launch.py --exit --disable-all-extensions`). Al ejecutar la celda 4, los instaladores de las extensiones corren detrás (fase 2, `--exit`). Ambos se solapan con tus descargas; la celda 7 espera. Logs: `/content/sd/logs/prewarm-base.log` y `prewarm-full.log`.
- Descargas de modelos/embeddings: 3 en paralelo, cada una con aria2 (16 conexiones).
- No se puede evitar descargar torch (varios GB) en cada runtime nuevo de Colab: no hay caché persistente sin Google Drive (no implementado).

**Latent Modifier no se instala**: el README actual de reForge lo da por integrado (acordeón *Classic UNet Tweaks* en txt2img) y Forge lo trae en `extensions-builtin`. La URL antigua `Panchovix/sd_forge_latent_modifier` ya no existe. El lanzador solo comprueba y te informa.

**ReActor**: antes de lanzar se fijan `onnx==1.16.1` e `insightface==0.7.3` (las versiones de su `requirements.txt`) con `uv --no-deps`, para no chocar con el `protobuf==3.20.0` de la UI. Si `import onnx` falla, prueba `protobuf==3.20.3`.

## Descargas
Civitai sirve en `civitai.com` (SFW), `civitai.red` (catálogo completo) y `civitai.green`: los tres se reconocen, la key se envía solo a esos hosts y, si falla uno, se prueba el espejo. Antes un enlace `.red`/`.green` se trataba como URL genérica: el nombre salía del final de la URL (un número), sin extensión y sin key.
El nombre real se obtiene de la API, del `Content-Disposition` o de la redirección al CDN; si aun así falta la extensión, se deduce del contenido (safetensors / pickle). Los archivos sin extensión que ya tengas en las carpetas de modelos se renombran al ejecutar las celdas 5 y 7 (si el nombre es un ID de versión de Civitai, se recupera su nombre real).
Cada archivo se valida al terminar (cabecera safetensors, no-HTML, tamaño esperado de Civitai). Si Civitai devuelve una página de login en vez del modelo, ya no queda un `.safetensors` falso: se borra y el informe dice por qué (con el estado HTTP).

## Archivos de requisitos
`requirements.txt` = dependencias del lanzador (solo `uv`; el resto es librería estándar). Cada UI instala las suyas en su venv. Para paquetes extra usa el campo *EXTRA_PIP* (celda 3).

## Estado real
Verificado aquí: sintaxis, tests de lógica pura (`python -m unittest discover -s tests`) y la lógica del visor JS en un DOM simulado (`npm i jsdom && node tests/js/test_gallery.js`: 23 comprobaciones; **no** es Gradio real) y la cadena de descarga + mensajes de error contra un servidor local.
**No ejecutado en Colab de principio a fin.** Corregido a partir de un log real de ejecución:
- reForge `main` exige Python 3.11–3.14 (probado en 3.12); con 3.10 fallaba al instalar torch. Ahora usa 3.12.
- ReActor ya no está en GitHub → URL de Codeberg.
- Latent Modifier ya no es built-in en reForge → se clona aparte.
- Los errores de descarga/clonado ahora muestran la causa real (antes solo el comando).
- Descargas de Civitai: aria2 con token y, si falla, curl con cabecera `Authorization`, más sondeo HTTP (401/403/404...).

## Corregido a partir de logs reales (2.ª ronda)
- zrok 2.x emite JSON y la URL sin `https://` (`xxxx.shares.zrok.io`): ahora se parsea (el túnel sí se creaba; fallaba mi regex).
- `MPLBACKEND` heredado de Colab rompía matplotlib en el venv: el entorno del hijo se sanea.
- ReActor: faltaba `insightface` en el venv; antes de lanzar se intenta instalar (receta sin verificar, ver abajo).
- Regional Prompter falla en reForge (`shared.batch_cond_uncond`): ahora solo se instala en a1111.
- Sin checkpoint, reForge lanza `FileNotFoundError`: el lanzador avisa antes de arrancar.

## Corregido a partir de logs reales (3.ª ronda)
- zrok ya devolvió URL pública en tu log.
- Latent Modifier: integrado, no se clona (la URL que usé no existía).
- ReActor: mi paso previo instalaba el último insightface (2.1) y un onnx 1.23 incompatible con protobuf 3.20.0; ahora versiones exactas.
- Descargas: validación de contenido, extensión deducida del formato de Civitai y salida con tamaño/velocidad.

## Suposiciones / desconocido
- onnx 1.16.1 con protobuf 3.20.0: se asume compatible en ejecución (la metadata de onnx pide >=3.20.2); si no, el fallback instala protobuf 3.20.3 y la UI podría volver a fijar 3.20.0 al arrancar.
- `--exit` y `--disable-all-extensions` en reForge: si no existen, la UI arranca en el prewarm, se detecta y se detiene (las dependencias ya quedan instaladas).
- insightface en Linux/Python 3.12: se compila con `--no-build-isolation` (Cython); no verificado. Si falla, el informe muestra el error pip.
- `onnxruntime-gpu` con el CUDA del driver de Colab: si falla se prueba `onnxruntime` (CPU).
- Que torch resuelva en 3.12 para reForge: es la hipótesis más probable del fallo `torch==2.15.0` (esa versión no aparecía para Python 3.10), pero no está comprobado. Si falla, usa `TORCH_COMMAND`.
- Compatibilidad del driver de Colab con el índice CUDA que elija cada UI.
- Python y flags de `forge`/`classic`/`neo` más allá de lo documentado.
- Causa exacta del fallo previo de Civitai (aria2 rc=22): el log no la mostraba; la versión nueva la imprime.
- ReActor: el modelo `inswapper_128.onnx` no se descarga aquí (URL no verificada).
- Embeddings: IDs de EasyNegative/badhandv4/FastNegativeV2 verificados con metadatos de Civitai; DeepNegativeV1 (5637) con una sola fuente.

## Seguridad
La URL de zrok es pública: usa `usuario:clave`. Las keys escritas en la celda 2 quedan en el notebook: bórralas antes de guardar/compartir una copia. Los secretos se enmascaran en logs.
