"""ComfyUI execution events for the currently submitted workflow."""
from collections import deque
import threading
import time
import uuid

_lock = threading.RLock()
_pending = deque(maxlen=64)
_state = {}
_connected = False


def start_tracking(prompt, asama=None):
    token = uuid.uuid4().hex
    nodes = {str(k): v.get("class_type", "") for k, v in prompt.items()}
    loras, ornekleyiciler = [], []
    for node in prompt.values():
        inputs = node.get("inputs", {})
        if isinstance(file := inputs.get("lora_name"), str):
            strength = inputs.get("strength_model", inputs.get("strength"))
            loras.append({"dosya": file, "guc": strength if isinstance(strength, (int, float)) else None,
                            "bolgesel": node.get("class_type") == "Krea2LoRA"})
        if node.get("class_type") in ("KSampler", "KSamplerAdvanced"):
            setting = {k: inputs[k] for k in ("steps", "cfg", "sampler_name", "scheduler", "denoise")
                    if isinstance(inputs.get(k), (int, float, str))}
            seed = inputs.get("seed", inputs.get("noise_seed"))
            if isinstance(seed, int):
                setting["seed"] = str(seed)
            if setting:
                ornekleyiciler.append(setting)
    with _lock:
        _state.clear()
        _pending.clear()
        _state.update(token=token, prompt_id=None, nodes=nodes, asama=asama,
                      baslangic=time.time(), olay_zamani=None, olay="gonderiliyor",
                      node=None, adim=None, basladi=False, loralar=loras, ornekleyiciler=ornekleyiciler)
    return token


def attach_prompt(token, prompt_id):
    with _lock:
        if _state.get("token") == token:
            _state["prompt_id"] = prompt_id
            for message in _pending:
                record_event(message)
            _pending.clear()


def finish_tracking(token):
    with _lock:
        if _state.get("token") == token:
            _state.clear()
            _pending.clear()


def set_connection(enabled):
    global _connected
    with _lock:
        _connected = enabled


def record_event(message):
    if not isinstance(message, dict):
        return
    kind, data = message.get("type"), message.get("data")
    if (kind not in ("execution_start", "executing", "progress", "execution_success", "execution_error")
            or not isinstance(data, dict)):
        return
    with _lock:
        if _state and not _state.get("prompt_id"):
            _pending.append(message)
            return
        if not _state.get("prompt_id") or data.get("prompt_id") != _state["prompt_id"]:
            return
        _state["basladi"] = True
        _state.update(olay=kind, olay_zamani=time.time())
        if kind == "executing":
            _state.update(node=data.get("node"), adim=None)
        elif kind == "progress":
            node = data.get("node")
            if node is not None:
                _state["node"] = node
            v, max_ = data.get("value"), data.get("max")
            if isinstance(v, (int, float)) and isinstance(max_, (int, float)) and max_ > 0:
                _state["adim"] = {"v": v, "max": max_}


def snapshot():
    with _lock:
        if not _state:
            return None
        node = _state.get("node")
        return {k: _state.get(k) for k in ("asama", "baslangic", "olay_zamani", "olay", "adim", "basladi", "loralar", "ornekleyiciler")} | {
            "bagli": _connected, "node": node,
            "sinif": _state["nodes"].get(str(node)) if node is not None else None,
        }
