"""2D v2 sohbet kaydi: tek sohbet, sunucuda (telefon ve PC ayni sohbeti gorur).

version her degisiklikte artar (sayfa gecmisi yeniden ceker). epoch Temizle'de artar: temizlemeden once
baslamis bir tur bittiginde cevabini yeni sohbete yazmasin diye.
"""
import threading
import time
import uuid

from generation import engine as pipeline_engine
from .storage_migration import migrate_path

PATH = migrate_path(pipeline_engine.KOK / "user" / "twod_sohbet.json", "{previous}_sohbet.json")
MAX_MESSAGES = 200

_lock = threading.Lock()


def _read():
    data = pipeline_engine.read_json(PATH)
    drafts = data.get("drafts", {})
    for draft in drafts.values():
        if "aspect" in draft:
            draft["aspect"] = pipeline_engine.legacy_saved_ratio(draft["aspect"])
    return {
        "version": data.get("version", 0),
        "epoch": data.get("epoch", 0),
        "messages": data.get("messages", []),
        # Prompt taslaklari: {"D1": {...}}. Duzeltme ayni id'de surumu artirir; siraya giden metin buradaki metindir.
        "drafts": drafts,
        "draft_runs": data.get("draft_runs", {}),
        "archived_drafts": data.get("archived_drafts", {}),
        "draft_sequence": data.get("draft_sequence", 0),
        "deleted_draft_ids": data.get("deleted_draft_ids", []),
    }


def load():
    with _lock:
        return _read()


def new_message(role, text, **extra):
    return {"id": uuid.uuid4().hex[:12], "role": role, "text": text, "created": time.time(), **extra}


def append(message, epoch=None):
    """Mesaji ekler. epoch verilmis ve arada Temizle'ye basilmissa yazmaz, None doner."""
    with _lock:
        data = _read()
        if epoch is not None and data["epoch"] != epoch:
            return None
        data["messages"] = [*data["messages"], message][-MAX_MESSAGES:]
        data["version"] += 1
        pipeline_engine.write_json(PATH, data)
        return data


def clear():
    with _lock:
        data = _read()
        archived = data["archived_drafts"]
        runs = {key: value for key, value in data["draft_runs"].items()
                if key.split(":", 1)[0] in archived}
        data.update(version=data["version"] + 1, epoch=data["epoch"] + 1,
                    messages=[], drafts={}, draft_runs=runs)
        pipeline_engine.write_json(PATH, data)


def save_draft(fields, revises=None, epoch=None):
    """Yeni taslak (D1, D2...) ya da revises verilmisse o taslagin yeni surumu. Taslak sozlugu ya da hata metni doner."""
    with _lock:
        data = _read()
        if epoch is not None and data["epoch"] != epoch:
            return "The chat was cleared; nothing was saved."
        drafts = data["drafts"]
        # Model ayni taslagi ikinci kez kaydedebiliyor: ayni icerik varsa yeni kayit acilmaz. Hata olarak donmez;
        # "Error" goren model baska bir sey denemeye kalkip istenmemis taslak uretiyordu (2026-12-10).
        for old in drafts.values():
            if all(old.get(key) == value for key, value in fields.items() if key not in ("title", "description")):
                metadata = {key: fields[key] for key in ("title", "description") if fields.get(key)}
                if any(old.get(key) != value for key, value in metadata.items()):
                    old.update(metadata)
                    data["version"] += 1
                    pipeline_engine.write_json(PATH, data)
                return {**old, "unchanged": True}
        if revises:
            old = drafts.get(revises)
            if not old:
                return f"There is no draft {revises}."
            draft = {**old, **fields, "version": old["version"] + 1, "updated": time.time()}
        else:
            ids = drafts.keys() | data["archived_drafts"].keys() | set(data["deleted_draft_ids"])
            number = 1 + max(data["draft_sequence"],
                             max((int(k[1:]) for k in ids if k[1:].isdigit()), default=0))
            data["draft_sequence"] = number
            draft = {"id": f"D{number}", "version": 1, **fields, "updated": time.time()}
        drafts[draft["id"]] = draft
        data["version"] += 1
        pipeline_engine.write_json(PATH, data)
        return draft


def get_draft(draft_id):
    with _lock:
        return _read()["drafts"].get(draft_id)



def mark_draft_queued(draft, tokens=()):
    """Only stamp the exact saved revision that successfully reached the queue."""
    with _lock:
        data = _read()
        current = data["drafts"].get(draft["id"])
        if not current or current["version"] != draft["version"] or current.get("updated") != draft.get("updated"):
            return
        current["queued_version"] = draft["version"]
        if tokens:
            key = f"{draft['id']}:{draft['version']}"
            data["draft_runs"].setdefault(key, []).extend(tokens)
        data["version"] += 1
        pipeline_engine.write_json(PATH, data)


def set_draft_archived(draft_id, version, archived):
    """Move an exact revision without removing its production receipts."""
    from . import draft_jobs

    with _lock:
        data = _read()
        source = data["drafts"] if archived else data["archived_drafts"]
        target = data["archived_drafts"] if archived else data["drafts"]
        draft = source.get(draft_id)
        if not draft or draft["version"] != version or draft_id in target:
            raise ValueError("Taslak bulunamadı veya sürümü değişti.")
        if archived:
            runs = {key: tokens for key, tokens in data["draft_runs"].items()
                    if key.split(":", 1)[0] == draft_id}
            if any(job["waiting"] or job["running"] or job["unknown"]
                   for job in draft_jobs.snapshot(runs).values()):
                raise ValueError("Aktif veya doğrulanmamış üretim arşivlenemez.")
            if draft.get("queued_version") == version and not runs.get(f"{draft_id}:{version}"):
                raise ValueError("Üretim durumu doğrulanamadı.")
        target[draft_id] = source.pop(draft_id)
        if archived:
            draft["archived_at"] = time.time()
        else:
            draft.pop("archived_at", None)
        data["version"] += 1
        pipeline_engine.write_json(PATH, data)
        return data


def delete_archived_draft(draft_id, version):
    """Remove archived prompt metadata only; never touch generated files."""
    from . import draft_jobs

    with _lock:
        data = _read()
        draft = data["archived_drafts"].get(draft_id)
        if not draft or draft["version"] != version:
            raise ValueError("Arşiv kaydı bulunamadı veya sürümü değişti.")
        runs = {key: tokens for key, tokens in data["draft_runs"].items()
                if key.split(":", 1)[0] == draft_id}
        if any(job["waiting"] or job["running"] or job["unknown"]
               for job in draft_jobs.snapshot(runs).values()):
            raise ValueError("Aktif veya doğrulanmamış üretim silinemez.")
        if draft.get("queued_version") == version and not runs.get(f"{draft_id}:{version}"):
            raise ValueError("Üretim durumu doğrulanamadı.")
        del data["archived_drafts"][draft_id]
        for key in runs:
            del data["draft_runs"][key]
        data["deleted_draft_ids"].append(draft_id)
        data["version"] += 1
        pipeline_engine.write_json(PATH, data)
        return data


def set_draft_favorite(draft_id, version, favorite, tragedy=False):
    """Persist a favorite on either active or archived cards."""
    with _lock:
        data = _read()
        draft = data["drafts"].get(draft_id) or data["archived_drafts"].get(draft_id)
        if not draft or draft["version"] != version:
            raise ValueError("Taslak bulunamadı veya sürümü değişti.")
        if bool(draft.get("favorite")) != favorite or bool(draft.get("tragedy")) != tragedy:
            draft["favorite"] = favorite
            draft["tragedy"] = tragedy
            data["version"] += 1
            pipeline_engine.write_json(PATH, data)
        return data


def auto_archive_drafts(limit=4):
    """Keep recent cards visible; move only fully successful production cards."""
    from . import draft_jobs

    with _lock:
        data = _read()
        drafts = data["drafts"]
        excess = max(0, len(drafts) - limit)
        if not excess:
            return data
        jobs = draft_jobs.snapshot(data["draft_runs"])
        ordered = sorted(drafts.values(), key=lambda draft: draft.get("updated", 0))
        moved = 0
        for draft in ordered[:-limit]:
            draft_id = draft["id"]
            job = jobs.get(f"{draft_id}:{draft['version']}")
            related = [value for key, value in jobs.items() if key.split(":", 1)[0] == draft_id]
            if not job or not job["total"] or job["completed"] != job["total"]:
                continue
            if any(value["waiting"] or value["running"] or value["unknown"]
                   or value["failed"] or value["cancelled"] for value in related):
                continue
            draft["archived_at"] = time.time()
            data["archived_drafts"][draft_id] = drafts.pop(draft_id)
            moved += 1
        if moved:
            data["version"] += 1
            pipeline_engine.write_json(PATH, data)
        return data


def expire_archived_drafts(retention_seconds=86400, now=None):
    """Remove only expired, unstarred, fully successful archived metadata."""
    from . import draft_jobs

    now = time.time() if now is None else now
    with _lock:
        data = _read()
        jobs = draft_jobs.snapshot(data["draft_runs"])
        expired = []
        for draft_id, draft in data["archived_drafts"].items():
            archived_at = draft.get("archived_at")
            if draft.get("favorite") or not isinstance(archived_at, (int, float)):
                continue
            if now - archived_at < retention_seconds:
                continue
            job = jobs.get(f"{draft_id}:{draft['version']}")
            related = [value for key, value in jobs.items() if key.split(":", 1)[0] == draft_id]
            if not job or not job["total"] or job["completed"] != job["total"]:
                continue
            if any(value["waiting"] or value["running"] or value["unknown"]
                   or value["failed"] or value["cancelled"] for value in related):
                continue
            expired.append(draft_id)
        for draft_id in expired:
            del data["archived_drafts"][draft_id]
            data["deleted_draft_ids"].append(draft_id)
        if expired:
            expired_ids = set(expired)
            data["draft_runs"] = {
                key: tokens for key, tokens in data["draft_runs"].items()
                if key.split(":", 1)[0] not in expired_ids
            }
            data["version"] += 1
            pipeline_engine.write_json(PATH, data)
        return data


def prune_missing_archived_outputs():
    """Remove archive cards whose confirmed outputs have all been deleted."""
    from core.state import CIKTI
    from . import draft_jobs

    def missing(draft, output):
        if not isinstance(output, str) or not output:
            return False
        try:
            path = (CIKTI / output).resolve()
            if not path.is_relative_to(CIKTI) or path == CIKTI:
                return False
            if draft.get("model") == "h3":
                if path.parent != CIKTI:
                    return False
                path = path / f"{path.name}.mp4"
            try:
                path.stat()
                return False
            except FileNotFoundError:
                return True
        except (OSError, ValueError, RuntimeError):
            return False

    with _lock:
        data = _read()
        runs = {key: tokens for key, tokens in data["draft_runs"].items()
                if key.split(":", 1)[0] in data["archived_drafts"]}
        jobs = draft_jobs.snapshot(runs)
        removed = set()
        for draft_id, draft in data["archived_drafts"].items():
            key = f"{draft_id}:{draft['version']}"
            job = jobs.get(key)
            related = [value for name, value in jobs.items() if name.split(":", 1)[0] == draft_id]
            if not job or not job["total"] or job["completed"] != job["total"]:
                continue
            if any(value["waiting"] or value["running"] or value["unknown"]
                   or value["failed"] or value["cancelled"] for value in related):
                continue
            outputs = [output for value in related for output in value["outputs"]]
            if outputs and all(missing(draft, output) for output in outputs):
                removed.add(draft_id)
        if removed:
            for draft_id in removed:
                del data["archived_drafts"][draft_id]
            data["deleted_draft_ids"].extend(sorted(removed))
            data["draft_runs"] = {key: tokens for key, tokens in data["draft_runs"].items()
                                  if key.split(":", 1)[0] not in removed}
            data["version"] += 1
            pipeline_engine.write_json(PATH, data)
        return data
