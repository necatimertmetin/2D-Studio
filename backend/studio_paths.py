import os
from pathlib import Path

from studio_config import load_config


def comfy_root(project):
    root = os.environ.get("STUDIO_COMFY_ROOT") or load_config()["comfyui"].get("root") or Path(project).resolve().parent / "ComfyUI"
    return Path(root).expanduser().resolve()
