"""Versioned English compatibility routes for the running aiohttp application.

These are *not* FastAPI handlers or new DTO contracts. Each mapped URL invokes the
existing legacy handler under the same application middleware, and retains its
original method, body, query, authorization and runtime side effects.

The map is intentionally explicit: adding a new legacy route should not silently
publish a new external API surface. Full typed migrations replace entries gradually.
"""
from collections import Counter

from aiohttp import web

# Canonical legacy URL -> initial English v1 compatibility URL.
# No invented URL parameters: existing payload and query contracts are preserved.
V1_COMPAT_PATHS = {
    "/api/events": "/api/v1/events",
    "/api/cevir": "/api/v1/assistant/translate",
    "/api/gceviri": "/api/v1/images/translate",
    "/api/qwen_oturum": "/api/v1/assistant/sessions",
    "/api/llm_model": "/api/v1/assistant/model",
    "/api/foto_prompt": "/api/v1/assistant/image-prompts",
    "/api/foto_uret": "/api/v1/assistant/image-generation",
    "/api/qwen_bol": "/api/v1/assistant/story-segments",
    "/api/baslat": "/api/v1/jobs/start",
    "/api/devam": "/api/v1/jobs/resume",
    "/api/yeniden_dene": "/api/v1/jobs/retry",
    "/api/anahtar_onay": "/api/v1/jobs/keyframes/approve",
    "/api/anahtar_yenile": "/api/v1/jobs/keyframes/regenerate",
    "/api/durdur": "/api/v1/jobs/stop",
    "/api/bitir": "/api/v1/jobs/finish",
    "/api/rife": "/api/v1/assets/interpolate",
    "/api/sbs": "/api/v1/assets/side-by-side",
    "/api/birlestir": "/api/v1/assets/merge",
    "/api/ses": "/api/v1/audio/process",
    "/api/duzenle": "/api/v1/images/edit",
    "/api/duzenle_toplu": "/api/v1/images/batch-edit",
    "/api/bolgesel": "/api/v1/images/regional-edit",
    "/api/bolgesel_toplu": "/api/v1/images/batch-regional-edit",
    "/api/buyut": "/api/v1/images/upscale",
    "/api/video_yukle": "/api/v1/videos/upload",
    "/api/gorsel_yukle": "/api/v1/images/upload",
    "/api/sira": "/api/v1/queue/actions",
    "/api/detay": "/api/v1/jobs/details",
    "/api/kutuphane_yukle": "/api/v1/library/upload",
    "/api/sahne_gorseller": "/api/v1/scenes/images",
    "/api/sahne_puanlar": "/api/v1/scenes/ratings",
    "/api/sahne_onizleme": "/api/v1/scenes/preview",
    "/api/sahne_kuyruk": "/api/v1/scenes/queue",
    "/api/sahne_gorsel": "/api/v1/scenes/render",
    "/api/duzenle_tekrar": "/api/v1/images/re-edit",
    "/api/comfy_yeniden": "/api/v1/system/comfy/restart",
    "/api/comfy_kapat": "/api/v1/system/comfy/stop",
    "/api/kapat": "/api/v1/system/shutdown",
    "/api/hepsi_yeniden": "/api/v1/system/restart-all",
    "/api/web_yeniden": "/api/v1/system/restart-server",
    "/api/pc_hazirla": "/api/v1/system/power/prepare",
    "/api/pc_yeniden": "/api/v1/system/power/restart",
    "/api/pc_iptal": "/api/v1/system/power/cancel",
    "/api/loralar": "/api/v1/loras",
    "/api/gorsel_loralar": "/api/v1/loras/image",
    "/api/krea_otomatik_loralar": "/api/v1/loras/automatic",
    "/api/lora_kapaklari": "/api/v1/loras/covers",
    "/api/lora_klasoru": "/api/v1/loras/open-directory",
    "/api/lora_civitai": "/api/v1/loras/fetch-previews",
    "/api/klasorde_goster": "/api/v1/assets/reveal-in-folder",
    "/api/lora_not": "/api/v1/loras/notes",
    "/api/durum": "/api/v1/system/status",
    "/api/isler": "/api/v1/jobs",
    "/api/workflow_sabit": "/api/v1/workflows/default-prompt",
    "/api/h3_ayar": "/api/v1/videos/h3/options",
    "/api/uretim_tahmini": "/api/v1/jobs/estimate",
    "/api/profiller": "/api/v1/presets",
    "/api/parcalar": "/api/v1/prompt-parts",
    "/api/parca": "/api/v1/prompt-parts/update",
    "/api/profil": "/api/v1/presets/update",
    "/api/bekci_log": "/api/v1/system/watchdog/log",
    "/api/h3_specs": "/api/v1/videos/h3/benchmarks",
    "/api/uretim_olcumleri": "/api/v1/system/generation-metrics",
    "/api/galeri": "/api/v1/assets",
    "/api/puan": "/api/v1/assets/rate",
    "/api/kare": "/api/v1/videos/frame",
    "/api/promptlar": "/api/v1/prompts",
    "/api/senaryolar": "/api/v1/scenarios",
    "/api/prompt": "/api/v1/prompts/update",
    "/api/onizleme": "/api/v1/jobs/preview",
    "/api/vr_oynatici": "/api/v1/videos/vr-player",
    "/api/foto_link": "/api/v1/images/share-link",
    "/api/video_elif/yukle": "/api/v1/videos/reference/upload",
    "/api/video_elif/video": "/api/v1/videos/reference/video",
    "/api/video_elif/kare": "/api/v1/videos/reference/frame",
    "/api/lora_egitim/klasor": "/api/v1/training/datasets/browse",
    "/api/lora_egitim/kucuk": "/api/v1/training/datasets/thumbnail",
    "/api/lora_egitim/klasor_sec": "/api/v1/training/datasets/select",
    "/api/lora_egitim/aciklama": "/api/v1/training/datasets/caption",
    "/api/lora_egitim/kontrol": "/api/v1/training/datasets/validate",
    "/api/lora_egitim/sorun": "/api/v1/training/datasets/issues",
    "/api/lora_egitim/baslat": "/api/v1/training/start",
    "/api/lora_egitim/iptal": "/api/v1/training/cancel",
    "/api/lora_egitim/secim": "/api/v1/training/selection",
    "/api/lora_egitim/secim_durum": "/api/v1/training/selection/status",
    "/api/lora_egitim/secim_iptal": "/api/v1/training/selection/cancel",
    "/api/lora_egitim/durum": "/api/v1/training/status",
    "/api/parcadan_yeniden": "/api/v1/jobs/regenerate-from-segment",
    "/api/twod/send": "/api/v1/assistant/messages",
    "/api/twod/stop": "/api/v1/assistant/stop",
    "/api/twod/clear": "/api/v1/assistant/clear",
    "/api/twod/queue": "/api/v1/assistant/queue",
    "/api/twod/status": "/api/v1/assistant/status",
    "/api/twod/history": "/api/v1/assistant/history",
    "/api/twod/memory": "/api/v1/assistant/memory",
    "/api/twod/tasks": "/api/v1/assistant/tasks",
    "/api/twod/presets": "/api/v1/assistant/production-presets",
    "/api/twod/retry-cover": "/api/v1/assistant/covers/retry",
    "/api/twod/favorite": "/api/v1/assistant/drafts/favorite",
    "/api/twod/archive": "/api/v1/assistant/drafts/archive",
    "/api/twod/archive/delete": "/api/v1/assistant/drafts/archive/delete",
    "/api/soyaagaci": "/api/v1/assets/lineage",
    "/api/album-defaults": "/api/v1/audio/album-defaults",
    "/api/muzik-modeller": "/api/v1/music/models",
    "/api/muzik-referans": "/api/v1/music/references",
    "/api/muzik": "/api/v1/music",
    "/api/ses-kapak": "/api/v1/audio/covers",
    "/api/ses-dalgasi": "/api/v1/audio/waveform",
    "/api/ses-baslik": "/api/v1/audio/title",
    "/api/ses-galeri": "/api/v1/audio/gallery",
    "/api/studio_config": "/api/v1/studio/config",
    "/api/studio_config/pick_path": "/api/v1/studio/config/pick-path",
    "/api/studio_config/validate": "/api/v1/studio/config/validate",
    "/api/studio_config/check": "/api/v1/studio/config/check",
    "/api/sil": "/api/v1/trash/move",
    "/api/cop": "/api/v1/trash",
    "/api/cop_geri": "/api/v1/trash/restore",
    "/api/cop_sil": "/api/v1/trash/delete",
    # Dynamic assistant routes are matched by their exact canonical path.
    "/api/twod/tasks/{id}": "/api/v1/assistant/tasks/{id}",
}

RESERVED_PATHS = {"/api/v1/docs", "/api/v1/openapi.json"}


def register_v1_routes(app: web.Application) -> dict:
    """Add explicit aliases to currently registered aiohttp routes.

    Returns a coverage report. Registration must occur after the feature modules
    but before the documentation endpoints and the SPA catchall.
    """
    original_routes = list(app.router.routes())
    registrations = []
    seen = set()
    covered = set()
    for route in original_routes:
        old = route.resource.canonical
        new = V1_COMPAT_PATHS.get(old)
        if not new:
            continue
        key = (route.method, new)
        if new in RESERVED_PATHS or new == old:
            raise ValueError(f"Invalid v1 mapping: {old} -> {new}")
        if key in seen:
            raise ValueError(f"Conflicting v1 alias for {key}")
        seen.add(key)
        registrations.append((route.method, new, route.handler))
        covered.add(old)
    # Detect collisions between separately mapped URLs *before* mutating the app.
    duplicate_targets = [
        url for url, count in Counter(V1_COMPAT_PATHS.values()).items() if count > 1
    ]
    if duplicate_targets:
        raise ValueError(f"Ambiguous v1 aliases: {duplicate_targets}")
    for method, new, handler in registrations:
        app.router.add_route(method, new, handler)
    return {
        "registered_operations": len(registrations),
        "covered_legacy_paths": len(covered),
        "unregistered_mappings": sorted(set(V1_COMPAT_PATHS) - covered),
    }
