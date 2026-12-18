"""Datos puros: UIs soportadas, extensiones, embeddings, mapas de carpetas.

Todo lo marcado "ASSUMED" no se pudo verificar contra un build real; ver README.
"""
from __future__ import annotations

from dataclasses import dataclass, field

FORGE_FAMILY = ("reforge", "forge", "classic", "neo")
ALL_UIS = ("a1111", "reforge", "forge", "classic", "neo")


@dataclass(frozen=True)
class UISpec:
    key: str
    label: str
    repo: str
    branch: str  # "" = rama por defecto del remoto
    python: str
    flags: tuple[str, ...]
    setuptools_pin: str = ""
    note: str = ""


UIS: dict[str, UISpec] = {
    "a1111": UISpec(
        "a1111", "AUTOMATIC1111",
        "https://github.com/AUTOMATIC1111/stable-diffusion-webui", "",
        "3.10",
        ("--xformers", "--enable-insecure-extension-access", "--no-download-sd-model", "--api"),
        setuptools_pin="69.5.1",  # ASSUMED: workaround conocido para CLIP/pkg_resources
        note="Python 3.10 por compatibilidad con sus pins; torch lo instala su propio launch.py.",
    ),
    "reforge": UISpec(
        "reforge", "reForge (Panchovix)",
        "https://github.com/Panchovix/stable-diffusion-webui-reForge", "main",
        "3.12",  # el propio reForge main avisa: "tested with 3.12, supports 3.11 to 3.14"
        ("--enable-insecure-extension-access", "--no-download-sd-model", "--api"),
    ),
    "forge": UISpec(
        "forge", "Forge (lllyasviel)",
        "https://github.com/lllyasviel/stable-diffusion-webui-forge", "",
        "3.10",  # ASSUMED
        ("--enable-insecure-extension-access", "--no-download-sd-model", "--api"),
        setuptools_pin="69.5.1",  # ASSUMED
    ),
    "classic": UISpec(
        "classic", "Forge Classic (Haoming02)",
        "https://github.com/Haoming02/sd-webui-forge-classic", "classic",
        "3.11",  # ASSUMED: no verificado
        ("--enable-insecure-extension-access", "--api"),  # ASSUMED
    ),
    "neo": UISpec(
        "neo", "Forge Neo (Haoming02)",
        "https://github.com/Haoming02/sd-webui-forge-classic", "neo",
        "3.13",  # documentado en su README
        ("--uv", "--api"),  # --uv y --api documentados
        note="Instala su propio torch (README: torch 2.10 cu130). Si tu GPU/driver no lo soporta, usa TORCH_COMMAND.",
    ),
}

# Carpetas compartidas entre UIs (relativas a la raíz de cada UI).
SHARED_SUBDIRS: dict[str, str] = {
    "checkpoint": "models/Stable-diffusion",
    "lora": "models/Lora",
    "vae": "models/VAE",
    "embedding": "embeddings",
    "controlnet": "models/ControlNet",
    "upscaler": "models/ESRGAN",
    "text_encoder": "models/text_encoder",  # Krea 2, Z-Image, Qwen-Image, Flux.2... (README de Forge Neo)
}

# Carpetas extra que una UI concreta espera además de las anteriores (kind -> ruta relativa a la UI).
# Forge Neo "movió la carpeta embeddings dentro de models" (README de Neo); se enlazan ambas.
UI_EXTRA_LINKS: dict[str, dict[str, str]] = {"neo": {"embedding": "models/embeddings"}}

# Tipo de modelo de la API de Civitai -> clave de SHARED_SUBDIRS (ASSUMED: según docs de la API)
CIVITAI_TYPES: dict[str, str] = {
    "Checkpoint": "checkpoint",
    "LORA": "lora",
    "LoCon": "lora",
    "DoRA": "lora",
    "TextualInversion": "embedding",
    "VAE": "vae",
    "Controlnet": "controlnet",
    "Upscaler": "upscaler",
}


@dataclass(frozen=True)
class ExtSpec:
    key: str
    url: str
    only_for: tuple[str, ...] = ()  # vacío = todas
    note: str = ""
    url_by_ui: tuple[tuple[str, str], ...] = ()  # (ui, url alternativa)

    def url_for(self, ui: str) -> str:
        return dict(self.url_by_ui).get(ui, self.url)


EXTENSIONS: dict[str, ExtSpec] = {e.key: e for e in (
    ExtSpec("reactor", "https://codeberg.org/Gourieff/sd-webui-reactor",  # movido de GitHub a Codeberg
            
            note="Modelo inswapper: no se descarga aquí (ver README, sección 'Desconocido')."),
    ExtSpec("dynamic_prompts", "https://github.com/adieyal/sd-dynamic-prompts",
            note="Wildcards (__nombre__) en extensions/sd-dynamic-prompts/wildcards. Compatibilidad con Neo no garantizada."),
    ExtSpec("adetailer", "https://github.com/Bing-su/adetailer"),
    ExtSpec("tagcomplete", "https://github.com/DominikDoom/a1111-sd-webui-tagcomplete"),
    ExtSpec("civitai_browser", "https://github.com/BlafKing/sd-civitai-browser-plus",
            url_by_ui=(("neo", "https://github.com/eduardoabreu81/sd-civitai-browser-neo"),),
            note="En Neo se usa sd-civitai-browser-neo (solo Gradio 4)."),
    ExtSpec("infinite_image_browsing", "https://github.com/zanllp/sd-webui-infinite-image-browsing",
            url_by_ui=(("neo", "https://github.com/Dusky-dev/infinite-image-browsing-xl"),),
            note="Explorador de imágenes con descarga por lotes. En Neo: fork probado en Neo (el upstream tenía conflictos)."),
    ExtSpec("forge_neo_theme", "https://github.com/eduardoabreu81/forge-neo-theme", only_for=("neo",),
            note="Tema visual modular para Neo (colores de acento, tarjetas planas). No cambia el layout."),
    ExtSpec("lobe_theme_neo", "https://github.com/LeonWGal/lobe-theme-neo", only_for=("neo",),
            note="Tema Lobe adaptado a Forge Neo (Gradio 4). Opcional; el Lobe original da fallos de layout en Neo."),
    ExtSpec("ultimate_upscale", "https://github.com/Coyote-A/ultimate-upscale-for-automatic1111"),
    ExtSpec("tiled_diffusion", "https://github.com/pkuliyi2015/multidiffusion-upscaler-for-automatic1111"),
    ExtSpec("regional_prompter", "https://github.com/hako-mikan/sd-webui-regional-prompter", only_for=("a1111",),
            note="Falla en reForge (AttributeError shared.batch_cond_uncond, visto en log real)."),
    ExtSpec("controlnet", "https://github.com/Mikubill/sd-webui-controlnet", only_for=("a1111",),
            note="Forge/reForge traen ControlNet integrado (ASSUMED para classic/neo)."),
)}

DEFAULT_EXTENSIONS = ("reactor", "adetailer", "tagcomplete", "dynamic_prompts", "civitai_browser", "infinite_image_browsing",
                      "ultimate_upscale", "controlnet")



@dataclass(frozen=True)
class EmbeddingSpec:
    name: str
    civitai_version_id: int
    note: str = "SD 1.5"


# IDs de versión verificados contra metadatos de Civitai (.civitai.info espejados).
EMBEDDINGS: tuple[EmbeddingSpec, ...] = (
    EmbeddingSpec("EasyNegative", 9208),
    EmbeddingSpec("badhandv4", 20068),
    EmbeddingSpec("FastNegativeV2", 94057),
    EmbeddingSpec("DeepNegativeV1", 5637),  # ID visto en un gist público, sin segunda fuente
)


@dataclass
class Config:
    ui: str = "reforge"
    ref: str = ""                       # rama/tag/commit; "" = último de la rama por defecto
    update: bool = True                 # git pull si ya estaba clonado
    python: str = ""                    # "" = autodetecta lo que pide la UI; si no, el de UISpec
    torch_command: str = ""             # vacío = lo que decida el launch.py de la UI
    prewarm: bool = True                # instalar torch/dependencias en segundo plano al instalar la UI
    extra_pip: str = ""                 # paquetes pip extra para el venv, separados por espacio
    adaptive_ui: bool = True            # extensión local: galería grande/adaptable + botones de descarga
    adaptive_layout: bool = True        # False = solo botones/tira; sin columnas ni divisor (p. ej. con Lobe Theme)
    gradio_theme: str = ""              # nombre de la galería de temas de Gradio (Settings > Gradio theme); "" = no tocar
    tags_csv_url: str = ""              # tu lista de tags (CSV) -> TagComplete, como archivo principal
    tags_csv_name: str = ""             # nombre del archivo en tags/ ("" = el de la URL)
    wildcards_zip_url: str = ""         # zip de wildcards (URL directa o Google Drive) -> Dynamic Prompts
    gallery_height: str = "80vh"        # opción 'Gallery height' de Forge (CSS válido); "" = no tocar
    drive_outputs: bool = False         # guardar outputs/ en Google Drive (pide autorizar en la celda)
    outputs_sync_dir: str = ""          # p. ej. /content/drive/MyDrive/sd-outputs: copia las imágenes generadas
    extensions: tuple[str, ...] = DEFAULT_EXTENSIONS
    extra_extensions: str = ""          # texto: una URL por línea (admite "!git clone URL")
    preinstall_embeddings: bool = True
    embeddings: str = ""                # URLs/IDs extra, una por línea
    checkpoints: str = ""
    loras: str = ""
    vaes: str = ""
    controlnets: str = ""
    upscalers: str = ""
    text_encoders: str = ""
    extra_args: str = ""
    gradio_auth: str = ""               # "usuario:clave" (recomendado con URL pública)
    port: int = 7860
    use_zrok: bool = True
    zrok_version: str = ""              # vacío = última release de GitHub
    workdir: str = "/content/sd"

    def validate(self) -> None:
        if self.ui not in UIS:
            raise ValueError(f"UI desconocida {self.ui!r}; opciones: {sorted(UIS)}")
        if not (1024 <= self.port <= 65535):
            raise ValueError(f"Puerto fuera de rango: {self.port}")
        bad = [e for e in self.extensions if e not in EXTENSIONS]
        if bad:
            raise ValueError(f"Extensiones desconocidas: {bad}; opciones: {sorted(EXTENSIONS)}")
        if self.gradio_auth and ":" not in self.gradio_auth:
            raise ValueError("gradio_auth debe tener formato usuario:clave")
