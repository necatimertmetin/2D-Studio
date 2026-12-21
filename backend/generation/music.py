"""ACE-Step 1.5 music generation through the local ComfyUI queue."""
import random
import re
import time

from generation import engine
from generation.model_files import missing_models
from generation.comfy import fetch_comfy_queue, restart_comfy_process, start_background_job
from core.state import CIKTI, GIRDI, write_output_metadata, write_log

MODEL = "ace_step_1.5_turbo_aio.safetensors"
XL_MODEL = "acestep_v1.5_xl_turbo_bf16.safetensors"
STABLE_MODEL = "stable_audio_3_medium.safetensors"
STABLE_CLIP = "t5gemma_b_b_ul2.safetensors"
VOICE_FILE = re.compile(r"studio_voice_[a-f0-9]{32}\.(?:wav|mp3|flac|ogg|m4a)")


def voice_path(name):
    if not isinstance(name, str) or not VOICE_FILE.fullmatch(name):
        raise ValueError("Geçersiz vokal referansı.")
    path = (GIRDI / name).resolve()
    if not path.is_relative_to(GIRDI.resolve()) or not path.is_file():
        raise ValueError("Vokal referansı bulunamadı.")
    return path


def available_models():
    requirements = {
        "ace": [("checkpoints", MODEL)],
        "ace_xl": [("diffusion_models", XL_MODEL), ("checkpoints", MODEL)],
        "stable": [("checkpoints", STABLE_MODEL), ("text_encoders", STABLE_CLIP)],
    }
    missing = set(missing_models(engine.KOK, dict.fromkeys(item for group in requirements.values() for item in group), engine.SUNUCU))
    return [
        {"id": "ace", "name": "ACE-Step 1.5 Turbo",
         "available": not any(item in missing for item in requirements["ace"]), "lyrics": True, "reference": True},
        {"id": "ace_xl", "name": "ACE-Step 1.5 XL Turbo",
         "available": not any(item in missing for item in requirements["ace_xl"]), "lyrics": True, "reference": True},
        {"id": "stable", "name": "Stable Audio 3 Medium",
         "available": not any(item in missing for item in requirements["stable"]), "lyrics": False},
    ]


DIRECTORY = CIKTI / "audio" / "studio_music"


def track_name(description):
    phrase = re.split(r"[,;\n.!?]", description.strip(), maxsplit=1)[0].strip()
    if len(phrase) > 60:
        phrase = phrase[:60].rsplit(" ", 1)[0] or phrase[:60]
    return phrase[:1].upper() + phrase[1:] if phrase else "Müzik"


def workflow(description, lyrics, seconds, seed, bpm, key, language, name, meter="4", reference=None):
    graph = {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": MODEL}},
        "2": {"class_type": "ModelSamplingAuraFlow", "inputs": {"model": ["1", 0], "shift": 3}},
        "3": {"class_type": "TextEncodeAceStepAudio1.5", "inputs": {
            "clip": ["1", 1], "tags": description, "lyrics": lyrics or "[Instrumental]",
            "seed": seed, "bpm": bpm, "duration": seconds, "timesignature": meter,
            "language": language, "keyscale": key, "generate_audio_codes": True,
            "cfg_scale": 2.0, "temperature": 0.85, "top_p": 0.9, "top_k": 0, "min_p": 0.0}},
        "4": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["3", 0]}},
        "5": {"class_type": "EmptyAceStep1.5LatentAudio", "inputs": {"seconds": seconds, "batch_size": 1}},
        "6": {"class_type": "KSampler", "inputs": {
            "model": ["2", 0], "positive": ["3", 0], "negative": ["4", 0], "latent_image": ["5", 0],
            "seed": seed, "steps": 8, "cfg": 1, "sampler_name": "euler", "scheduler": "simple", "denoise": 1}},
        "7": {"class_type": "VAEDecodeAudioTiled", "inputs": {"samples": ["6", 0], "vae": ["1", 2], "tile_size": 512, "overlap": 64}},
        "8": {"class_type": "SaveAudioAdvanced", "inputs": {
            "audio": ["7", 0], "filename_prefix": f"audio/studio_music/{name}", "format": "mp3", "format.quality": "320k"}},
    }
    if reference:
        graph["3"]["inputs"]["generate_audio_codes"] = False
        graph["10"] = {"class_type": "LoadAudio", "inputs": {"audio": reference}}
        graph["11"] = {"class_type": "VAEEncodeAudio", "inputs": {"audio": ["10", 0], "vae": ["1", 2]}}
        graph["12"] = {"class_type": "ReferenceTimbreAudio", "inputs": {"conditioning": ["3", 0], "latent": ["11", 0]}}
        graph["6"]["inputs"]["positive"] = ["12", 0]
    return graph


def stable_workflow(description, seconds, seed, bpm, key, name):
    return {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": STABLE_MODEL}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": STABLE_CLIP, "type": "stable_audio", "device": "default"}},
        "3": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": f"{description}, {bpm} BPM, {key}"}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": ""}},
        "5": {"class_type": "EmptyLatentAudio", "inputs": {"seconds": seconds, "batch_size": 1}},
        "6": {"class_type": "KSampler", "inputs": {
            "model": ["1", 0], "positive": ["3", 0], "negative": ["4", 0], "latent_image": ["5", 0],
            "seed": seed, "steps": 8, "cfg": 1, "sampler_name": "lcm", "scheduler": "simple", "denoise": 1}},
        "7": {"class_type": "VAEDecodeAudioTiled", "inputs": {"samples": ["6", 0], "vae": ["1", 2], "tile_size": 512, "overlap": 64}},
        "8": {"class_type": "SaveAudioAdvanced", "inputs": {
            "audio": ["7", 0], "filename_prefix": f"audio/studio_music/{name}", "format": "mp3", "format.quality": "320k"}},
    }


def xl_workflow(description, lyrics, seconds, seed, bpm, key, language, name, meter="4", reference=None):
    graph = workflow(description, lyrics, seconds, seed, bpm, key, language, name, meter, reference)
    graph["9"] = {"class_type": "UNETLoader", "inputs": {"unet_name": XL_MODEL, "weight_dtype": "default"}}
    graph["2"]["inputs"]["model"] = ["9", 0]
    return graph


def run_queued_music(description, lyrics, seconds, seed, bpm, key, language, name, model="ace_xl", title="", meter="4", reference=None):
    def run():
        start = time.time()
        actual_seed = seed if seed is not None else random.randrange(2**53)
        if model == "stable":
            graph = stable_workflow(description, seconds, actual_seed, bpm, key, name)
        else:
            ace_workflow = xl_workflow if model == "ace_xl" else workflow
            if reference:
                voice_path(reference)
            graph = ace_workflow(description, lyrics, seconds, actual_seed, bpm, key, language, name, meter, reference)
        outputs = engine.submit_and_wait(graph)
        files = outputs.get("8", {}).get("audio", [])
        if not files:
            raise RuntimeError("ComfyUI müzik dosyası döndürmedi.")
        item = files[0]
        path = (CIKTI / item.get("subfolder", "") / item["filename"]).resolve()
        if not path.is_relative_to(DIRECTORY.resolve()) or not path.is_file():
            raise RuntimeError("Müzik çıktısı bulunamadı.")
        write_output_metadata(path, {"tur": "muzik", "title": title or track_name(description), "en": description, "lyrics": lyrics, "seconds": seconds,
                         "model": model, "meter": meter, "seed": actual_seed, "bpm": bpm, "key": key, "language": language,
                         "sure_sn": int(time.time() - start)})
        if fetch_comfy_queue():
            write_log("Müzik bitti; ComfyUI kuyruğundaki diğer işler bekleniyor.")
            while fetch_comfy_queue():
                time.sleep(2)
        write_log("Müzik bitti; ComfyUI yeniden başlatılıyor.")
        restart_comfy_process()
        return path.relative_to(CIKTI).as_posix()

    start_background_job("muzik", run)
