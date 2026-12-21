"""
Turkce (ya da herhangi bir dilde) hareket tarifini Wan 2.2'nin iyi anladigi Ingilizce prompta cevirir.
Locally Uncensored'in llama-server'i ile Qwen3.5-9B'yi ISLEMCIDE calistirir (VRAM Wan'a kalir),
cevirince sunucuyu kapatir (RAM geri verilir). gpu=True: ComfyUI kapaliyken (Zincir'in Qwen oturumu) GPU'da, cok daha hizli. Ayni metin ikinci kez cevrilmez (onbellek).

Elle deneme:  venv\\Scripts\\python.exe custom_nodes\\prompt_translation\\translator.py "kameraya bakip gulumsuyor"
"""
import base64
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

_legacy_server = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Locally Uncensored" / "lu-llama-server.exe"
SUNUCU_EXE = Path(os.environ.get("STUDIO_LLM_SERVER") or (_legacy_server if _legacy_server.is_file() else None) or shutil.which("lu-llama-server") or
                  shutil.which("llama-server") or _legacy_server).expanduser()
QWEN4_RUNTIME = Path(__file__).resolve().parents[2] / "tools" / "llama-qwen4-b12977"
QWEN4_SERVER = Path(os.environ.get("STUDIO_LLM_QWEN4_SERVER") or QWEN4_RUNTIME / "llama-server.exe").expanduser()
QWEN4_DIR = Path.home() / "Downloads"
GPU_CACHE_SETTINGS = {"ek": ["-fa", "on", "-ctk", "q8_0", "-ctv", "q8_0"]}
MODEL_DIR = Path(os.environ.get("STUDIO_LLM_MODELS") or Path(os.environ.get("APPDATA") or Path.home() / ".local" / "share") / "Locally Uncensored" / "models").expanduser()
QWEN4_UNCENSORED_DIR = MODEL_DIR / "Qwen4-Uncensored"
MODEL_PATHS = json.loads(os.environ.get("STUDIO_LLM_MODEL_PATHS") or "{}")
PROJECTION_PATHS = json.loads(os.environ.get("STUDIO_LLM_PROJECTION_PATHS") or "{}")
MODEL = Path(MODEL_PATHS.get("qwen") or MODEL_DIR / "Qwen3.5-9B-abliterated.Q4_K_M.gguf").expanduser()
MMPROJ = Path(PROJECTION_PATHS.get("qwen") or os.environ.get("STUDIO_LLM_MMPROJ") or MODEL_DIR / "Qwen3.5-9B.mmproj-F16.gguf").expanduser()
_legacy_omni = Path.home() / "Downloads" / "mmproj-qwen38-e03-omni-audio-bridge-bf16.gguf"
OMNI_MMPROJ = Path(os.environ.get("STUDIO_LLM_OMNI_MMPROJ") or
                   (_legacy_omni if _legacy_omni.is_file() else MODEL_DIR / _legacy_omni.name)).expanduser()
LLM_MODELLER = {
    "qwen": ("Tembel", MODEL, Path(PROJECTION_PATHS.get("qwen") or MMPROJ).expanduser()),
    "qwen4": ("Kâhin", Path(MODEL_PATHS.get("qwen4") or QWEN4_DIR / "Qwen4-35B-A3B-Q4_K_M-00001-of-00003.gguf").expanduser(),
              Path(PROJECTION_PATHS.get("qwen4") or QWEN4_DIR / "Qwen4-35B-A3B-mmproj-f16.gguf").expanduser(),
              {**GPU_CACHE_SETTINGS, "fit_mib": 1024}),
    "qwen4_uncensored": ("Kâhin · Serbest",
              Path(MODEL_PATHS.get("qwen4_uncensored") or QWEN4_UNCENSORED_DIR / "Qwen4-35B-A3B-Uncensored-Abliterated-Q4_K_M.gguf").expanduser(),
              Path(PROJECTION_PATHS.get("qwen4_uncensored") or QWEN4_UNCENSORED_DIR / "mmproj-BF16.gguf").expanduser(),
              {**GPU_CACHE_SETTINGS, "fit_mib": 1024}),
    "qwen4_hc_iq2": ("Kâhin · Obsidyen",
              Path(MODEL_PATHS.get("qwen4_hc_iq2") or MODEL_DIR / "Qwen4-HC-IQ2_M" / "Qwen4-35B-A3B-Uncensored-HC-IQ2_M.gguf").expanduser(),
              Path(PROJECTION_PATHS.get("qwen4_hc_iq2") or MODEL_DIR / "Qwen4-HC-IQ2_M" / "mmproj-Qwen4-35B-A3B-Uncensored-F16.gguf").expanduser(),
              {**GPU_CACHE_SETTINGS, "fit_mib": 1024}),
    "qwen38h": ("Bilge", Path(MODEL_PATHS.get("qwen38h") or MODEL_DIR / "Qwen3.8-27B-Uncensored-IQ2_M.gguf").expanduser(),
                Path(PROJECTION_PATHS.get("qwen38h") or MODEL_DIR / "mmproj-Qwen3.8-27B-Uncensored-F16.gguf").expanduser(),
                GPU_CACHE_SETTINGS),
}
FOTO_LLM_MODELLER = {
    **LLM_MODELLER,
    "qwen38_iq4_xs": ("Bilge · Qwen 27B IQ4_XS", Path(MODEL_PATHS.get("qwen38_iq4_xs") or MODEL_DIR / "Qwen3.8-27B-Uncensored-IQ4_XS.gguf").expanduser(),
                      Path(PROJECTION_PATHS.get("qwen38_iq4_xs") or LLM_MODELLER["qwen38h"][2]).expanduser(), {**LLM_MODELLER["qwen38h"][3], "ngl": "48"}),
}
COMFY_ROOT = Path(os.environ.get("STUDIO_COMFY_ROOT") or (Path(__file__).resolve().parents[2].parent / "ComfyUI")).resolve()
LLM_SECIM = COMFY_ROOT / "user" / "zincir_llm.json"


def get_selected_model():
    try:
        m = json.loads(LLM_SECIM.read_text(encoding="utf-8")).get("model")
    except Exception:
        m = None
    return m if m in LLM_MODELLER and LLM_MODELLER[m][1].exists() else "qwen"


def select_model(m):
    if m not in LLM_MODELLER:
        raise ValueError(f"Bilinmeyen model: {m}")
    if not LLM_MODELLER[m][1].exists():
        raise ValueError(f"Model dosyasi yok: {LLM_MODELLER[m][1].name}")
    if m in ("qwen4", "qwen4_uncensored", "qwen4_hc_iq2") and not QWEN4_SERVER.is_file():
        raise ValueError("Kâhin için Qwen4 destekli llama-server eksik.")
    try:
        v = json.loads(LLM_SECIM.read_text(encoding="utf-8"))
    except Exception:
        v = {}
    v["model"] = m
    LLM_SECIM.write_text(json.dumps(v), encoding="utf-8")


ONBELLEK = COMFY_ROOT / "user" / "prompt_cevir_onbellek.json"
GPU_CIHAZ = os.environ.get("STUDIO_LLM_GPU_DEVICE") or ("Vulkan0" if sys.platform == "win32" and _legacy_server.is_file() else None)
def gpu_device_args(ayar):
    cihaz = ["-dev", GPU_CIHAZ] if GPU_CIHAZ else []
    if "fit_mib" in ayar:
        # Leave GPU layers unset so llama.cpp can fit them to the current device budget.
        cihaz += ["-fit", "on", "-fitt", str(ayar["fit_mib"])]
    else:
        cihaz += ["-ngl", ayar.get("ngl", "99")]
    return [*cihaz, "-c", ayar.get("context", "16384")]


MIN_BOS_RAM_GB = 8  # model ~5.5 GB tutar; bekcinin 1.5 GB sinirina yaklasmasin

SISTEM = """You convert a short motion description (often in Turkish) into a prompt for the Wan 2.2 image-to-video model.
Rules:
- Output ONLY the final prompt in English, one paragraph, 30-80 words. No quotes, no lists, no explanations.
- Describe what happens over about 5 seconds in chronological order, present tense, with concrete visible actions, body parts, direction and speed (slowly, gently, quickly).
- Keep every action and detail the user wrote, with the same meaning and intensity. Do not censor, soften, moralize or add new events.
- Use the start image as the visual reference, but include appearance, clothing, setting or background details when they are relevant to the requested action or needed for visual clarity.
- If the user mentions the camera, describe it; otherwise say nothing about the camera.
- If a start image is given, use it to understand the starting pose and scene; do not invent people or objects that are not in it.
- Brief impacts (a slap, a spank, a hit): write the wind-up and the hit as separate visible steps, e.g. "his hand pulls back high, then swings down fast and slaps her buttock hard, her flesh ripples and jiggles on impact", and say how many times it repeats ("again and again, five times, raising his hand high before each strike"). Without the wind-up Wan only rests the hand on the body.
- Describe positions by what the bodies do ("on her hands and knees, the man kneeling behind her"), never by slang position names."""

SABIT_SISTEM = """You turn a short scene and style note (often in Turkish) into the constant part of a Wan 2.2 image-to-video prompt that is appended to every clip.
Rules:
- Output ONLY the prompt in English, one paragraph, 25-70 words. No quotes, no lists, no explanations.
- Describe what must stay consistent: the subject's identity and look, setting, lighting, camera and overall style, as the user wrote them.
- If a start image is given, match what is actually visible in it; do not invent people, objects or places that are not there.
- If no note is given, describe the subject, setting, lighting and style visible in the start image.
- "Esmer" means dark-haired, not dark-skinned.
- Focus on details that should remain consistent across clips. Include actions or changes only when the user explicitly wants them to be part of the constant scene description.- Keep every detail the user wrote with the same meaning. Do not add unrelated details or vague filler like "specific lighting" or "consistent identity"; name concrete details or leave them out.
Example: "kumsalda beyaz bikinili sarışın kadın bağcığını çözer ve gülümser" -> A blonde woman in a white bikini standing on a sandy beach at sunset, warm golden backlight, gentle waves behind her, realistic photo, shallow depth of field."""

REVIZE_SISTEM = """You revise an English prompt for a Wan 2.2 image-to-video clip according to the user's change request (often in Turkish).
Rules:
- Output ONLY the revised prompt in English, one paragraph. No quotes, no lists, no explanations.
- Apply the requested change exactly, with the same meaning and intensity. Do not censor, soften or moralize.
- Keep everything the change does not touch as it was, including length and style.
- If a start image is given, use it to understand the scene; do not invent people or objects that are not in it."""

BOL_SISTEM = """You split one story (often in Turkish) into consecutive clips for the Wan 2.2 image-to-video model. Each clip starts from the last frame of the previous clip.
Rules:
- Output ONLY a JSON array of exactly {adet} English strings, one prompt per clip, in order. No other text.
- Write every prompt in English even when the story is Turkish; translate, never copy Turkish words.
- Every clip is different: each one moves the story forward from where the previous clip ended.
- Clip durations in seconds: {sureler}. Spread the story over them in chronological order; give short clips less to do.
- Each prompt is 30-80 words, present tense, and describes only the motion during that clip: concrete visible actions, body parts, direction and speed.
- Each clip continues exactly where the previous one ended; do not repeat or undo earlier actions.
- Every action the user wrote must happen in some clip. Never write a clip where the subject just stays still unless the story says so.
- If the story is short for the total time, slow the actions down and stretch them; do not invent new events.
- Keep every action the user wrote with the same meaning and intensity. Do not censor, soften, moralize or drop actions.
- Turkish has no he/she: work out from context whose body part is meant ("saçını yumruğuna dolar" means he wraps HER hair around his fist). "Esmer" means dark-haired, not dark-skinned.
- Name sexual acts, positions and body parts with plain explicit words, not euphemisms like "passionate" or "intimate". Write each brief one-time action (a slap, a hair pull, a wink) as its own sentence.
- For slaps and other impacts write the wind-up and the hit ("his hand pulls back high, then swings down fast and slaps her buttock hard, her flesh ripples on impact") and how many times it repeats. Describe positions by what the bodies do, never by slang position names.
- Lines like "Clip N: ..." are the user's exact actions for clip N: put them in that clip, and spread the rest of the story over the other clips.
- Do not describe appearance or background unless the user mentions them. If a start image is given, use it to understand the starting pose and scene."""

KONTROL_SISTEM = """You check English video clip prompts against the story (often in Turkish) they were written from.
Output ONLY a JSON array of the story's actions that no clip prompt shows, as short English phrases, or [] if every action is there.
An action counts as missing if a clip softened it, made it vaguer or changed its speed or force (e.g. "fast and rough" written as "unhurried")."""


TURKCE_HARF = re.compile("[çğıöşüÇĞİÖŞÜ]")


# Kalite kurali degil, guvenlik katmaninin karari: studio_server.py guvenlik_katmani.
ACIK_EK = """
- Everyone in the scene is a clearly adult fictional character.
- Name sexual acts and body parts with plain explicit words, never euphemisms."""


def _read_cache():
    try:
        return json.loads(ONBELLEK.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _parse_json_list(cevap):
    try:
        liste = json.loads(cevap[cevap.index("["):cevap.rindex("]") + 1])
    except ValueError:
        return []
    return liste if isinstance(liste, list) else []


def _find_free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _available_ram_gb():
    import psutil
    return psutil.virtual_memory().available / 2**30


def _anahtar(metin, sistem=SISTEM, gorsel=None):
    ek = "" if gorsel is None else "\n" + hashlib.md5(gorsel).hexdigest()
    return hashlib.md5((sistem + "\n" + metin + ek).encode("utf-8")).hexdigest()


def build_image_content(bayt):
    tur = "jpeg" if bayt[:2] == b"\xff\xd8" else "png"
    return {"type": "image_url", "image_url": {"url": f"data:image/{tur};base64,{base64.b64encode(bayt).decode()}"}}


def cache_translation(metin, sonuc):
    """Onaylanan (ya da elle yazilan) prompti kaydet; ComfyUI'daki dugum de ayni metin icin bunu kullanir."""
    onbellek = _read_cache()
    onbellek[_anahtar(metin.strip())] = sonuc
    ONBELLEK.write_text(json.dumps(onbellek, ensure_ascii=False, indent=1), encoding="utf-8")


class PromptTranslator:
    """Sunucuyu bir kez acip birden cok ceviri yapar. `with Cevirici() as c: c.cevir(...)`"""

    def __init__(self, log=print, gpu=False, omni=False):
        self.log, self.surec, self.port, self.gpu, self.llm = log, None, None, gpu, None
        self.omni = omni and OMNI_MMPROJ.exists()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def _start_server(self, model_id=None):
        if self.surec:
            return
        self.llm = (model_id or get_selected_model()) if self.gpu else "qwen"
        kayit = FOTO_LLM_MODELLER[self.llm]
        ad, model, mmproj = kayit[:3]
        if self.omni and self.llm == "qwen38h":
            mmproj = OMNI_MMPROJ
        ayar = kayit[3] if len(kayit) > 3 else {}
        server = QWEN4_SERVER if self.llm in ("qwen4", "qwen4_uncensored", "qwen4_hc_iq2") else SUNUCU_EXE
        for yol in (server, model):
            if not yol.exists():
                raise RuntimeError(f"Prompt Cevir: bulunamadi: {yol}")
        bos = _available_ram_gb()
        if not self.gpu and bos < MIN_BOS_RAM_GB:
            raise RuntimeError(f"Prompt Cevir: bos RAM {bos:.1f} GB, en az {MIN_BOS_RAM_GB} GB gerekli. "
                               "Ceviriyi kapatip (aktif=false) Ingilizce yazabilirsin.")
        self.port = _find_free_port()
        self.log(f"[PromptCevir] {ad} ({model.stem}) {'GPUda' if self.gpu else 'islemcide'} aciliyor (bos RAM {bos:.1f} GB)...")
        # GPU'da sohbet gecmisi de sigsin diye baglam daha uzun
        cihaz = gpu_device_args(ayar) if self.gpu else ["-dev", "none", "-ngl", "0", "-c", "8192"]
        self.surec = subprocess.Popen(
            [str(server), "-m", str(model), "--port", str(self.port), "--host", "127.0.0.1",
             *cihaz, *ayar.get("ek", []), "--reasoning-budget", "1024" if self.gpu else "0", "--log-disable",
             *(["--mmproj", str(mmproj), *([] if self.gpu else ["--no-mmproj-offload"])] if mmproj.exists() else [])],
            cwd=str(server.parent), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        bas, surec = time.time(), self.surec
        while True:
            if self.surec is not surec:  # acilirken kapat() cagrildi (Zincir: "Qwen'i kapat", 2026-11-25)
                raise RuntimeError("Prompt Cevir: acilis iptal edildi.")
            if surec.poll() is not None:
                kod = surec.returncode
                self.surec = None
                raise RuntimeError(f"Prompt Cevir: llama-server kapandi (kod {kod}).")
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/health", timeout=2) as r:
                    if r.status == 200:
                        return
            except Exception:
                pass
            if time.time() - bas > 180:
                self.close()
                raise RuntimeError("Prompt Cevir: model 3 dakikada acilmadi.")
            time.sleep(1)

    def close(self):
        if self.surec:
            self.surec.kill()
            self.surec.wait()
            self.surec = None

    def chat(self, messages, sicaklik, max_tokens, ek=None):
        """mesajlar: OpenAI bicimi; gorseller icin kullanici icerigine gorsel_icerik(bayt) eklenir.
        ek: istege bagli ek govde alanlari (or. {"response_format": {"type": "json_object"}}; videodan karakter, 2026-11-21)."""
        self._start_server()
        govde = json.dumps({"messages": messages, "temperature": sicaklik, "max_tokens": max_tokens,
                            "chat_template_kwargs": {"enable_thinking": False}, **(ek or {})}).encode()
        istek = urllib.request.Request(f"http://127.0.0.1:{self.port}/v1/chat/completions", data=govde,
                                       headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(istek, timeout=900) as r:
            cevap = json.loads(r.read())["choices"][0]["message"]["content"]
        # dusunme kapali olsa da model bazen acilisi olmayan bir </think> birakiyor
        sonuc = re.sub(r"<think>.*?</think>", "", cevap, flags=re.S).split("</think>")[-1].strip()
        if not sonuc:
            raise RuntimeError("Prompt Cevir: model bos cevap verdi.")
        return sonuc

    def _request_completion(self, sistem, metin, gorsel, sicaklik, max_tokens):
        # gorsel yalniz acik modelin mmproj'u varsa gider (Rocinante/Qwen3.8 gibi gormeyen modeller, 2026-12-08)
        gorur = FOTO_LLM_MODELLER[self.llm or "qwen"][2].exists()
        icerik = [build_image_content(gorsel), {"type": "text", "text": metin}] if gorsel is not None and gorur else metin
        return self.chat([{"role": "system", "content": sistem}, {"role": "user", "content": icerik}],
                           sicaklik, max_tokens).strip('"').strip()

    def translate(self, metin, yenile=False, gorsel=None, sistem=SISTEM):
        """yenile=True: onbellegi atla, daha serbest (farkli) bir ceviri uret.
        gorsel: baslangic gorseli (png/jpg bayt), mmproj varsa model onu da gorur."""
        metin = metin.strip()
        if not metin:
            return metin
        anahtar = _anahtar(metin, sistem, gorsel)
        if not yenile:
            kayitli = _read_cache().get(anahtar)
            if kayitli:
                self.log(f"[PromptCevir] onbellekten: {kayitli}")
                return kayitli
        bas = time.time()
        sonuc = self._request_completion(sistem, metin, gorsel, 0.8 if yenile else 0.3, 300)
        self.log(f"[PromptCevir] {time.time() - bas:.0f} sn: {sonuc}")
        onbellek = _read_cache()
        onbellek[anahtar] = sonuc
        ONBELLEK.write_text(json.dumps(onbellek, ensure_ascii=False, indent=1), encoding="utf-8")
        return sonuc

    def split_story(self, hikaye, sureler, gorsel=None, ek_kural=""):
        """Tek hikayeyi sureler kadar parcaya boler; parca sirasiyla Ingilizce prompt listesi dondurur."""
        sistem = BOL_SISTEM.format(adet=len(sureler), sureler=", ".join(f"{s:g}" for s in sureler)) + ek_kural
        metin, son = hikaye.strip(), None
        for deneme in range(3):  # model bazen yanlis sayida parca doner ya da eylem dusurur
            bas = time.time()
            parcalar = _parse_json_list(self._request_completion(sistem, metin, gorsel, 0.4 + 0.2 * deneme, 160 * len(sureler) + 200))
            self.log(f"[PromptCevir] bolme {time.time() - bas:.0f} sn")
            if len(parcalar) != len(sureler) or not all(isinstance(x, str) and x.strip() for x in parcalar):
                continue
            # model Turkce hikayeyi bazen cevirmeden kopyaliyor, hikayeyi ilk parcaya sikistirip gerisini ayni yaziyor
            if any(TURKCE_HARF.search(x) for x in parcalar) or len({x.strip() for x in parcalar}) < len(parcalar):
                self.log("[PromptCevir] bolmede Turkce ya da ayni parca var, yeniden")
                continue
            son = [x.strip() for x in parcalar]
            # 9B model sansursuz olsa da kisa, tek seferlik ya da sert eylemleri yumusatip atliyor; ikinci bir bakisla yakalanir
            eksik = _parse_json_list(self._request_completion(KONTROL_SISTEM, f"Story:\n{hikaye.strip()}\n\nClip prompts:\n" + "\n".join(f"{i}. {p}" for i, p in enumerate(son, 1)),
                                          None, 0, 200))
            if not eksik:
                return son
            self.log(f"[PromptCevir] bolmede eksik eylem: {eksik}")
            metin = f"{hikaye.strip()}\n\nThe last attempt left these out; every one must appear in a clip: {'; '.join(map(str, eksik))}"
        if son:
            return son
        raise RuntimeError(f"Prompt Cevir: model hikayeyi {len(sureler)} parcaya bolemedi, tekrar dene ya da hikayeyi biraz ac.")


def translate(metin, log=print):
    """Tek ceviri: sunucuyu acar, cevirir, kapatir (ComfyUI dugumu bunu kullanir)."""
    with PromptTranslator(log) as c:
        return c.translate(metin)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(translate(" ".join(sys.argv[1:]) or "kameraya bakip yavasca gulumsuyor"))
