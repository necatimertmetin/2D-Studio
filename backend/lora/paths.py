from pathlib import Path

from studio_paths import comfy_root

LORALAR = comfy_root(Path(__file__).resolve().parents[2]) / "models" / "loras"
KREA_LORA_GRUPLARI = ("character", "clothing", "style", "nsfw")
H3_LORALAR = LORALAR / "h3"


def lora_files():
    files = {}
    folders = (
        LORALAR, H3_LORALAR,
        *(LORALAR / "krea" / group for group in (*KREA_LORA_GRUPLARI, "edit")),
    )
    for folder in folders:
        for path in folder.glob("*.safetensors"):
            if path.is_file() and path.resolve().is_relative_to(LORALAR.resolve()):
                if path.name in files:
                    raise ValueError(f"Ayni adla birden fazla LoRA var: {path.name}")
                files[path.name] = path
    return files
