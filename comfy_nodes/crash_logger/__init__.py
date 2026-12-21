"""
Crash logger: her ComfyUI acilisinda otomatik calisir, workflow'a node eklemeye gerek yok.

user/crashlog/ altina her oturum icin bir dosya yazar:
  - her 2 sn: RAM, pagefile, ComfyUI process RAM, GPU dedicated/shared bellek
  - hangi node calisiyor, KSampler adimi, hatalar, ComfyUI log mesajlari
Her satir hemen diske yazilir (fsync), PC kilitlenip kapatilsa bile son satirlar kalir.
"""
import os
import sys
import time
import glob
import hashlib
import logging
import threading
import subprocess
import traceback
from datetime import datetime

import psutil

LOG_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "user", "crashlog")
KEEP_FILES = 15
INTERVAL = 2

os.makedirs(LOG_DIR, exist_ok=True)
for old in sorted(glob.glob(os.path.join(LOG_DIR, "comfy_*.log")))[:-(KEEP_FILES - 1)]:
    try:
        os.remove(old)
    except OSError:
        pass

LOG_PATH = os.path.join(LOG_DIR, datetime.now().strftime("comfy_%Y%m%d_%H%M%S.log"))
_lock = threading.Lock()
_fh = open(LOG_PATH, "a", encoding="utf-8")
_gpu = {"dedicated": "?", "shared": "?"}
_current = {"node": None, "type": None}


def write(kind, msg):
    line = f"{datetime.now().strftime('%H:%M:%S.%f')[:-3]} [{kind}] {msg}\n"
    with _lock:
        try:
            _fh.write(line)
            _fh.flush()
            os.fsync(_fh.fileno())
        except Exception:
            pass


def gb(b):
    return f"{b / 1024**3:.1f}GB"


# --- GPU bellegi: typeperf her ornegi bir satir olarak basar, en buyuk adaptoru aliyoruz (9070 XT) ---
def gpu_reader():
    try:
        p = subprocess.Popen(
            ["typeperf", r"\GPU Adapter Memory(*)\Dedicated Usage", r"\GPU Adapter Memory(*)\Shared Usage", "-si", str(INTERVAL)],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, text=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except Exception as e:
        write("WARN", f"typeperf baslatilamadi: {e}")
        return
    cols = None
    for raw in p.stdout:
        parts = [c.strip('" \r\n') for c in raw.split('","')]
        if len(parts) < 2:
            continue
        if cols is None:
            if "Dedicated Usage" in raw:
                cols = parts
            continue
        ded, sh = [], []
        for name, val in zip(cols[1:], parts[1:]):
            try:
                v = float(val)
            except ValueError:
                continue
            (ded if "Dedicated" in name else sh).append(v)
        if ded:
            _gpu["dedicated"] = gb(max(ded))
        if sh:
            _gpu["shared"] = gb(max(sh))


def sampler():
    proc = psutil.Process()
    while True:
        try:
            vm = psutil.virtual_memory()
            sw = psutil.swap_memory()
            write("MEM", f"RAM {gb(vm.used)}/{gb(vm.total)} ({vm.percent:.0f}%) bos {gb(vm.available)} | "
                         f"pagefile {gb(sw.used)}/{gb(sw.total)} | comfy {gb(proc.memory_info().rss)} | "
                         f"GPU ded {_gpu['dedicated']} shared {_gpu['shared']} | node {_current['type'] or '-'}")
        except Exception as e:
            write("WARN", f"sampler: {e}")
        time.sleep(INTERVAL)


# --- ComfyUI log mesajlari (model yukleme, "loaded partially" vb.) ---
class FileHandler(logging.Handler):
    def emit(self, record):
        try:
            write("LOG", self.format(record))
        except Exception:
            pass


_h = FileHandler(level=logging.INFO)
_h.setFormatter(logging.Formatter("%(levelname)s %(message)s"))
logging.getLogger().addHandler(_h)


# --- Sure tahmini icin: prompt/gorsel parmak izi (degisti mi?) ---
def _sig(prompt, nid, seen):
    # node'un ve ona bagli tum node'larin sabit degerleri (linkler takip edilir)
    if nid in seen or nid not in prompt:
        return ""
    seen.add(nid)
    parts = []
    for k, v in sorted(prompt[nid].get("inputs", {}).items()):
        if isinstance(v, list) and len(v) == 2 and isinstance(v[0], str):
            parts.append(_sig(prompt, v[0], seen))
        else:
            parts.append(f"{k}={v}")
    return "|".join(parts)


def _hash(s):
    return hashlib.md5(s.encode("utf-8")).hexdigest()[:8] if s else "-"


def run_params(prompt):
    pos = neg = ""
    for n in prompt.values():
        ins = n.get("inputs", {})
        p, ng = ins.get("positive"), ins.get("negative")
        if isinstance(p, list) and isinstance(ng, list) and "TextEncode" in (prompt.get(p[0], {}).get("class_type") or ""):
            pos, neg = _sig(prompt, p[0], set()), _sig(prompt, ng[0], set())
            break
    imgs = sorted(str(n.get("inputs", {}).get("image")) for n in prompt.values() if "LoadImage" in (n.get("class_type") or ""))
    # LoRA'lar adim suresini degistirir (GGUF'ta her adimda uygulanir): ad + guc, adet ve parmak izi
    loras = sorted(f"{n['inputs']['lora_name']}:{n['inputs'].get('strength_model')}" for n in prompt.values() if "lora_name" in n.get("inputs", {}))
    return f"pos={_hash(pos)} neg={_hash(neg)} img={_hash(','.join(imgs))} lora={len(loras)}x{_hash(','.join(loras))}"


# --- Sure tahmini icin: latent boyutu (kare/cozunurluk) ve adim sayisi ---
def _patch_sampler():
    try:
        import comfy.sample
    except Exception as e:
        write("WARN", f"comfy.sample bulunamadi: {e}")
        return
    orig = comfy.sample.sample

    def sample(model, noise, steps, cfg, sampler_name, scheduler, positive, negative, latent_image, *args, **kwargs):
        try:
            write("LATENT", f"shape={'x'.join(str(d) for d in latent_image.shape)} steps={steps}")
        except Exception:
            pass
        return orig(model, noise, steps, cfg, sampler_name, scheduler, positive, negative, latent_image, *args, **kwargs)

    comfy.sample.sample = sample

    # SamplerCustomAdvanced (H3 gibi) comfy.sample'a ugramaz, dogrudan guider'i cagirir.
    # KSampler da buradan gecer ama bekci calistirmanin ilk LATENT satirini kullanir, Wan'da degisen bir sey yok.
    import comfy.samplers
    orig_guider = comfy.samplers.CFGGuider.sample

    def guider_sample(self, noise, latent_image, sampler, sigmas, *args, **kwargs):
        try:
            write("LATENT", f"shape={'x'.join(str(d) for d in latent_image.shape)} steps={len(sigmas) - 1}")
        except Exception:
            pass
        return orig_guider(self, noise, latent_image, sampler, sigmas, *args, **kwargs)

    comfy.samplers.CFGGuider.sample = guider_sample


# --- Calisan node, adim ilerlemesi, hatalar ---
def _patch_server():
    try:
        from server import PromptServer
    except Exception as e:
        write("WARN", f"PromptServer bulunamadi: {e}")
        return
    orig = PromptServer.send_sync

    def send_sync(self, event, data, sid=None):
        try:
            if event == "execution_start":
                write("RUN", f"prompt basladi {data.get('prompt_id')}")
                # bekci paneli toplam sureyi tahmin edebilsin diye calisacak node'larin listesi
                try:
                    for item in self.prompt_queue.currently_running.values():
                        plan = ",".join(f"{k}:{v.get('class_type')}" for k, v in item[2].items())
                        write("PLAN", plan)
                        write("PARAMS", run_params(item[2]))
                except Exception:
                    pass
            elif event == "execution_cached":
                write("CACHED", ",".join(str(n) for n in data.get("nodes", [])))
            elif event == "executing":
                node = data.get("node") if isinstance(data, dict) else None
                if node is None:
                    write("RUN", "prompt bitti")
                    _current.update(node=None, type=None)
                else:
                    ntype = None
                    try:
                        q = self.prompt_queue.currently_running
                        for item in q.values():
                            ntype = item[2].get(node, {}).get("class_type")
                    except Exception:
                        pass
                    _current.update(node=node, type=ntype or node)
                    write("NODE", f"basladi #{node} {ntype or ''}")
            elif event == "progress":
                write("STEP", f"#{data.get('node')} {data.get('value')}/{data.get('max')}")
            elif event == "execution_error":
                write("ERROR", f"#{data.get('node_id')} {data.get('node_type')}: {data.get('exception_message')}")
            elif event == "execution_interrupted":
                write("RUN", "iptal edildi")
            elif event == "execution_success":
                write("RUN", "basariyla tamamlandi")
        except Exception:
            write("WARN", traceback.format_exc())
        return orig(self, event, data, sid)

    PromptServer.send_sync = send_sync


_old_hook = sys.excepthook


def _excepthook(t, v, tb):
    write("CRASH", "".join(traceback.format_exception(t, v, tb)))
    _old_hook(t, v, tb)


sys.excepthook = _excepthook

write("INFO", f"crash_logger basladi, pid {os.getpid()}, python {sys.version.split()[0]}")
_patch_server()
_patch_sampler()
threading.Thread(target=gpu_reader, daemon=True).start()
threading.Thread(target=sampler, daemon=True).start()
print(f"[crash_logger] log: {LOG_PATH}")

NODE_CLASS_MAPPINGS = {}
NODE_DISPLAY_NAME_MAPPINGS = {}
