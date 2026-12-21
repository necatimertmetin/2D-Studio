"""Cache conditioning and latents across a ComfyUI restart to free encoder memory."""
from pathlib import Path

import torch
import folder_paths


def _cache_path(name):
    directory = Path(folder_paths.get_user_directory()) / "kosul"
    directory.mkdir(parents=True, exist_ok=True)
    return directory / f"{Path(name).name}.pt"


def _cpu(x):
    if torch.is_tensor(x):
        return x.detach().cpu()
    if isinstance(x, dict):
        return {k: _cpu(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return type(x)(_cpu(v) for v in x)
    return x


class SaveConditioning:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"positive": ("CONDITIONING",), "latent": ("LATENT",), "ad": ("STRING", {"default": "kosul"})}}

    RETURN_TYPES = ()
    FUNCTION = "save"
    OUTPUT_NODE = True
    CATEGORY = "zincir"

    def save(self, positive, latent, **inputs):
        torch.save({"positive": _cpu(positive), "latent": _cpu(latent)}, _cache_path(inputs["ad"]))
        return ()


class LoadConditioning:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"ad": ("STRING", {"default": "kosul"})}}

    RETURN_TYPES = ("CONDITIONING", "LATENT")
    FUNCTION = "load"
    CATEGORY = "zincir"

    @classmethod
    def IS_CHANGED(cls, **inputs):
        path = _cache_path(inputs["ad"])
        return path.stat().st_mtime if path.exists() else ""

    def load(self, **inputs):
        data = torch.load(_cache_path(inputs["ad"]), map_location="cpu", weights_only=False)
        return (data["positive"], data["latent"])


NODE_CLASS_MAPPINGS = {"H3KosulKaydet": SaveConditioning, "H3KosulYukle": LoadConditioning}
