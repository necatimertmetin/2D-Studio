"""Resolve model availability through ComfyUI's registered model paths."""
import json
import urllib.error
import urllib.request
from pathlib import Path

from studio_config import load_config


MODEL_INPUTS = {"ckpt_name": "checkpoints", "unet_name": "diffusion_models",
                "clip_name": "text_encoders", "vae_name": "vae", "lora_name": "loras"}


def model_name(folder, name, mappings=None):
    if mappings is None:
        mappings = load_config()["comfyui"].get("model_files", {})
    return mappings.get(f"{folder}/{name.replace(chr(92), '/')}", name).replace("\\", "/")


def resolve_workflow_models(workflow):
    mappings = load_config()["comfyui"].get("model_files", {})
    if not mappings:
        return workflow
    result = {}
    for key, node in workflow.items():
        inputs = node.get("inputs", {})
        changed = {field: model_name(folder, value, mappings) for field, value in inputs.items()
                   if (folder := MODEL_INPUTS.get(field)) and isinstance(value, str)}
        result[key] = {**node, "inputs": {**inputs, **changed}} if changed else node
    return result


def registered_models(server, folder, registered):
    if folder not in registered:
        try:
            with urllib.request.urlopen(f"{server}/models/{folder}", timeout=1) as response:
                names = json.load(response)
            if not isinstance(names, list):
                raise ValueError("Invalid model list")
            registered[folder] = {name.replace("\\", "/") for name in names if isinstance(name, str)}
        except (OSError, ValueError, urllib.error.URLError):
            registered[folder] = set()
    return registered[folder]


def model_exists(root, folders, name, server, registered):
    name = model_name(folders[0], name)
    if any((Path(root) / "models" / folder / name).is_file() for folder in folders):
        return True
    return name.replace("\\", "/") in registered_models(server, folders[0], registered)


def missing_models(root, requirements, server, registered=None):
    registered = registered if registered is not None else {}
    return [(folder, name) for folder, name in requirements
            if not model_exists(root, (folder,), name, server, registered)]


def registered_lora(name, server, registered):
    names = registered_models(server, "loras", registered)
    name = name.replace("\\", "/")
    if name in names:
        return name
    matches = [path for path in names if path.rsplit("/", 1)[-1] == name]
    return matches[0] if len(matches) == 1 else None
