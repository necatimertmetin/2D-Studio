"""Local Studio configuration. Environment overrides take precedence."""
import json
import os
import shutil
import socket
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path, PurePosixPath


FIELDS = {
    "comfyui": {"root": str, "python": str, "launch_args": list, "profile": str, "model_files": dict},
    "llm": {"server_executable": str, "models_directory": str, "mmproj": str,
            "omni_mmproj": str, "gpu_device": str, "model_paths": dict, "projection_paths": dict},
    "storage": {"output_directory": str},
}

LLM_ENV = {"server_executable": "STUDIO_LLM_SERVER", "models_directory": "STUDIO_LLM_MODELS",
           "mmproj": "STUDIO_LLM_MMPROJ", "omni_mmproj": "STUDIO_LLM_OMNI_MMPROJ",
           "gpu_device": "STUDIO_LLM_GPU_DEVICE", "model_paths": "STUDIO_LLM_MODEL_PATHS",
           "projection_paths": "STUDIO_LLM_PROJECTION_PATHS"}


def config_path():
    if os.environ.get("STUDIO_CONFIG"):
        return Path(os.environ["STUDIO_CONFIG"]).expanduser()
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData/Roaming")
        return base / "2D Studio" / "config.json"
    base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "2d-studio" / "config.json"


def media_path():
    paths = [os.environ.get("PATH", "")]
    if sys.platform == "win32" and os.environ.get("LOCALAPPDATA"):
        paths.append(str(Path(os.environ["LOCALAPPDATA"]) / "Microsoft/WinGet/Links"))
    return os.pathsep.join(paths)


def validate_config(data):
    if not isinstance(data, dict):
        raise ValueError("Studio config bir JSON nesnesi olmalı")
    data = migrate_config(data)
    version = data.get("schema_version", 1)
    if type(version) is not int or version != 1:
        raise ValueError(f"Desteklenmeyen Studio config sürümü: {version}")
    if data.keys() - (FIELDS.keys() | {"schema_version"}):
        raise ValueError("Studio config içinde bilinmeyen bölüm var")
    result = {"schema_version": 1}
    for section, fields in FIELDS.items():
        values = data.get(section, {})
        if not isinstance(values, dict) or values.keys() - fields.keys():
            raise ValueError(f"Geçersiz config bölümü: {section}")
        result[section] = {}
        for key, value in values.items():
            if value is None:
                continue
            if not isinstance(value, fields[key]) or (isinstance(value, str) and not value.strip()):
                raise ValueError(f"Geçersiz config değeri: {section}.{key}")
            if isinstance(value, list) and not all(isinstance(arg, str) and arg for arg in value):
                raise ValueError(f"Geçersiz argüman listesi: {section}.{key}")
            if isinstance(value, dict):
                if section == "comfyui" and key == "model_files":
                    for source, target in value.items():
                        if not isinstance(source, str) or not isinstance(target, str):
                            raise ValueError("Model eşlemeleri metin olmalı.")
                        folder, separator, name = source.partition("/")
                        if folder not in {"checkpoints", "diffusion_models", "text_encoders", "vae", "loras"} or not separator or "\\" in source or not model_relative_path(name) or not model_relative_path(target):
                            raise ValueError("Model eşlemeleri kayıtlı klasörde göreli dosya yolları olmalı.")
                elif not all(isinstance(k, str) and k.strip() and isinstance(v, str)
                             and Path(v).expanduser().is_absolute() for k, v in value.items()):
                    raise ValueError(f"Mutlak model yolları gerekli: {section}.{key}")
            if section == "comfyui" and key == "profile" and value not in {"auto", "amd", "nvidia", "cpu"}:
                raise ValueError("Donanım profili auto, amd, nvidia veya cpu olmalı")
            if key in {"root", "python", "server_executable", "models_directory", "mmproj", "omni_mmproj", "output_directory"}:
                if not Path(value).expanduser().is_absolute():
                    raise ValueError(f"Mutlak yol gerekli: {section}.{key}")
            result[section][key] = value
    return result


def model_relative_path(value):
    path = PurePosixPath(value.replace("\\", "/"))
    return bool(value and not path.is_absolute() and ":" not in value and "\0" not in value
                and all(part not in {".", ".."} for part in value.replace("\\", "/").split("/"))
                and path.name)


def migrate_config(data):
    version = data.get("schema_version", 1)
    if type(version) is int and version == 0:
        return {**data, "schema_version": 1}
    return data


def load_config(path=None):
    path = Path(path) if path is not None else config_path()
    if not path.exists():
        return validate_config({})
    try:
        return validate_config(json.loads(path.read_text(encoding="utf-8-sig")))
    except (ValueError, OSError) as exc:
        raise ValueError(f"Studio config okunamadı ({path}): {exc}") from exc


def _write_config(data, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as f:
            temporary = Path(f.name)
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(temporary, path)
    finally:
        if temporary and temporary.exists():
            temporary.unlink()


def save_config(data, path=None):
    data = validate_config(data)
    path = Path(path) if path is not None else config_path()
    if path.exists():
        previous = load_config(path)
        stored_version = json.loads(path.read_text(encoding="utf-8-sig")).get("schema_version", 1)
        if previous == data and stored_version == 1:
            return
        _write_config(previous, path.with_suffix(path.suffix + ".bak"))
    _write_config(data, path)


def restore_config_backup(path=None):
    path = Path(path) if path is not None else config_path()
    backup = path.with_suffix(path.suffix + ".bak")
    if not backup.is_file():
        raise ValueError("Studio config yedeği bulunamadı.")
    restored = load_config(backup)
    swapped = False
    if path.exists():
        try:
            previous = load_config(path)
        except ValueError:
            with tempfile.NamedTemporaryFile(dir=path.parent, prefix=path.name + ".", suffix=".invalid", delete=False) as f:
                f.write(path.read_bytes())
        else:
            _write_config(previous, backup)
            swapped = True
    try:
        _write_config(restored, path)
    except OSError:
        if swapped:
            _write_config(restored, backup)
        raise
    return restored


def llm_environment():
    settings = load_config()["llm"]
    return {env: json.dumps(settings[key], ensure_ascii=False) if isinstance(settings[key], dict) else settings[key]
            for key, env in LLM_ENV.items() if key in settings and not os.environ.get(env)}


def import_legacy_settings(project, data):
    """Fill unset fields from the current environment without changing files."""
    config = validate_config(data)
    root = os.environ.get("STUDIO_COMFY_ROOT")
    python = os.environ.get("STUDIO_COMFY_PYTHON")
    if root:
        config["comfyui"].setdefault("root", root)
    elif (Path(project).parent / "main.py").is_file():
        config["comfyui"].setdefault("root", str(Path(project).parent.resolve()))
    if python:
        config["comfyui"].setdefault("python", python)
    elif "root" in config["comfyui"]:
        root = Path(config["comfyui"]["root"])
        candidate = root / "venv" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
        if candidate.is_file():
            config["comfyui"].setdefault("python", str(candidate.resolve()))
    for key, env in LLM_ENV.items():
        if os.environ.get(env):
            value = json.loads(os.environ[env]) if FIELDS["llm"][key] is dict else os.environ[env]
            config["llm"].setdefault(key, value)
    return validate_config(config)


def comfy_python(root):
    configured = os.environ.get("STUDIO_COMFY_PYTHON") or load_config()["comfyui"].get("python")
    return Path(configured).expanduser().resolve() if configured else Path(root) / "venv" / (
        "Scripts/python.exe" if sys.platform == "win32" else "bin/python")


def output_directory(root):
    configured = load_config()["storage"].get("output_directory")
    return Path(configured).expanduser().resolve() if configured else Path(root) / "output"


def check_setup(project):
    from studio_paths import comfy_root

    root = comfy_root(project)
    python = comfy_python(root)
    checks = [{"name": "ComfyUI", "ok": (root / "main.py").is_file(), "required": True},
              {"name": "Python", "ok": python.is_file(), "required": True}]
    for tool in ("ffmpeg", "ffprobe"):
        checks.append({"name": tool, "ok": shutil.which(tool, path=media_path()) is not None, "required": True})
    output = output_directory(root)
    parent = output
    while not parent.exists() and parent != parent.parent:
        parent = parent.parent
    checks.append({"name": "Çıktı klasörü", "ok": parent.is_dir() and os.access(parent, os.W_OK), "required": True})
    llm = load_config()["llm"]
    for key, label, directory in (("server_executable", "LLM sunucusu", False),
                                   ("models_directory", "LLM modelleri", True),
                                   ("mmproj", "Görsel mmproj", False), ("omni_mmproj", "Ses mmproj", False)):
        if key in llm:
            path = Path(llm[key]).expanduser()
            checks.append({"name": label, "ok": path.is_dir() if directory else path.is_file(), "required": False})
            if key == "models_directory" and path.is_dir():
                checks.append({"name": "Qwen GGUF", "ok": any(path.glob("*.gguf")), "required": False})
    for key, label in (("model_paths", "LLM modeli"), ("projection_paths", "LLM projection")):
        for model, path in llm.get(key, {}).items():
            checks.append({"name": f"{label} · {model}", "ok": Path(path).expanduser().is_file(), "required": False})
    try:
        with socket.create_connection(("127.0.0.1", 8188), timeout=0.5):
            connected = True
    except OSError:
        connected = False
    checks.append({"name": "ComfyUI bağlantısı (8188)", "ok": connected, "required": False})
    if sys.platform == "win32":
        checks.append({"name": "Windows watchdog", "ok": (root / "user/crashlog/watchdog.ps1").is_file(), "required": False})
    if connected:
        for node, required in (("KSampler", True), ("CLIPLoaderGGUF", False), ("TextEncodeAceStepAudio1.5", False)):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:8188/object_info/{node}", timeout=2) as response:
                    found = node in json.load(response)
            except (OSError, ValueError, urllib.error.URLError):
                found = False
            checks.append({"name": f"ComfyUI node · {node}", "ok": found, "required": required})
    return checks


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Studio config kurtarma")
    parser.add_argument("--restore-backup", action="store_true", required=True)
    parser.parse_args()
    try:
        restore_config_backup()
    except (ValueError, OSError) as exc:
        parser.exit(1, f"{exc}\n")
    print("Studio config yedeği geri yüklendi.")
