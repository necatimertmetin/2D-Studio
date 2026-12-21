import os
import time
from pathlib import Path


TRAINING_LOGS = (
    ("Görsel önbelleği (VAE)", "onbellek_latent.log"),
    ("Metin önbelleği (Qwen)", "onbellek_metin.log"),
    ("LoRA eğitimi (Musubi)", "egitim.log"),
)


def log_tail(path, lines, *, since=0):
    try:
        with path.open("rb") as stream:
            info = os.fstat(stream.fileno())
            if info.st_mtime < since:
                return "", None
            stream.seek(max(0, info.st_size - 65536))
            if stream.tell():
                stream.readline()
            value = stream.read(65536).decode("utf-8", errors="replace")
    except OSError:
        return "", None
    content = [line.rstrip() for line in value.splitlines() if line.strip()]
    return "\n".join(content[-lines:]), info.st_mtime if content else None


def watchdog_view(log_dir, training_root, training, hardware, running, *, now=None, received_at=None):
    now = time.time() if now is None else now
    events, _ = log_tail(log_dir / "watchdog.log", 100)
    active = training.get("durum") in ("hazirlaniyor", "calisiyor")
    state = "Bekçi çalışıyor" if running else "Bekçi süreci bulunamadı"
    if not training.get("ad"):
        console, _ = log_tail(log_dir / "watchdog-console.log", 70)
        sections = [f"Bekçi konsolu\n{console}" if console else "",
                    f"Bekçi olayları\n{events}" if events else ""]
        return state, "\n\n".join(filter(None, sections))

    name = training["ad"]
    started = (now if received_at is None else received_at) - training.get("gecen_sn", 0) - 3
    status = f"{name} · {training.get('asama') or training['durum']} · {training.get('adim', 0)}/{training.get('toplam', 0)} adım"
    lifecycle = "\n".join(training.get("log") or [])
    monitor, _ = log_tail(log_dir / "egitim_izleme.log", 35, since=started)
    sections = [f"Bekçi olayları\n{events}" if events else "",
                f"Eğitim durumu\n{lifecycle}" if lifecycle else "",
                f"Bekçi eğitim ölçümleri ve uyarıları\n{monitor}" if monitor else ""]
    if active and not monitor:
        sections.append("Bekçi bu eğitim için henüz izleme kaydı yazmadı.")
    phase = str(training.get("asama", ""))[:1]
    phase_index = int(phase) - 1 if phase in ("1", "2", "3") else None
    last_update = None
    if name not in (".", "..") and Path(name).name == name:
        for index, (label, filename) in enumerate(TRAINING_LOGS):
            content, updated = log_tail(training_root / "output" / name / filename, 150, since=started)
            if content:
                sections.append(f"{label}\n{content}")
            if index == phase_index:
                last_update = updated

    if active and last_update is not None:
        age = max(0, int(now - last_update))
        activity = f"Son aşama çıktısı {age} sn önce"
        if age >= 120:
            activity += " · Olası duraklama"
    elif active:
        activity = "Bu aşamadan çıktı bekleniyor"
    else:
        activity = training.get("hata") or training.get("sonuc") or ""
    metrics = []
    for key, label, unit in (("gpu_pct", "GPU", "%"), ("vram_used_gb", "VRAM", " GB"),
                             ("ram_free_gb", "Boş RAM", " GB")):
        value = hardware.get(key)
        if isinstance(value, (int, float)):
            metrics.append(f"{label} {value:g}{unit}")
    detail = " · ".join(filter(None, [state, activity, *metrics]))
    return f"{status}\n{detail}", "\n\n".join(filter(None, sections))
