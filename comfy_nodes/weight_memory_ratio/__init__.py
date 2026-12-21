"""
Agirlik orani (test icin, 2026-11-30): NVIDIA disi kartta ComfyUI, kismi yuklemede agirliklara bos VRAM'in en az
MIN_WEIGHT_MEMORY_RATIO'sunu (0.4) ayirir; Wan 0.5 MP'de bu 6.3 GB, kalan ~3 GB her adimda RAM'den tasinir.

user/zincir_agirlik_orani.txt varsa icindeki sayi (0.1-0.9) oran olur; dosya yoksa HICBIR SEY degismez.
ComfyUI acilisinda bir kez okunur: degistirince ComfyUI yeniden baslatilmali.
"""
import logging
from pathlib import Path

NODE_CLASS_MAPPINGS = {}

try:
    import folder_paths
    _DOSYA = Path(folder_paths.get_user_directory()) / "zincir_agirlik_orani.txt"
    if _DOSYA.exists():
        oran = float(_DOSYA.read_text(encoding="utf-8").strip())
        if 0.1 <= oran <= 0.9:
            import comfy.model_management as mm
            eski = mm.MIN_WEIGHT_MEMORY_RATIO
            mm.MIN_WEIGHT_MEMORY_RATIO = oran
            logging.info(f"[weight_memory_ratio] MIN_WEIGHT_MEMORY_RATIO {eski} -> {oran} ({_DOSYA})")
        else:
            logging.warning(f"[weight_memory_ratio] gecersiz oran {oran}, dokunulmadi")
except Exception as e:  # ComfyUI acilisini asla bozmasin
    logging.warning(f"[weight_memory_ratio] okunamadi: {e}")
