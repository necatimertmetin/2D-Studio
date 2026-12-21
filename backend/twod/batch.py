"""Crash-resumable batch image prompts: plan first, enqueue second, never resend a slot with a new receipt."""
import asyncio
import json
import re
import time
from dataclasses import replace
from uuid import uuid4

from core import state
from lora.catalog import chat_character_loras
from llm.api import get_selected_model
from . import context, image, llm, task_tools

MAX_BATCH = 40
CHUNK = 3

def new_batch(goal, count, queue=True, start_now=False, minutes=360):
    from . import tasks
    if type(count) is not int or not 5 <= count <= MAX_BATCH:
        raise ValueError("Toplu üretim 5–40 farklı görsel gerektirir.")
    if not isinstance(goal, str) or not goal.strip() or len(goal) > 5000:
        raise ValueError("Toplu üretim için açık bir hedef gerekli.")
    if type(minutes) is not int or not 1 <= minutes <= 720:
        raise ValueError("Süre bütçesi 1–720 dakika olmalı.")
    task = tasks.new_task({"mode": "agent", "text": goal.strip(), "minutes": minutes,
                           "generations": count, "retries": 0})
    task["mode"] = "batch"
    task["batch"] = {"total": count, "entries": [], "queue": bool(queue),
                     "start_now": bool(start_now), "errors": 0, "chunk_size": CHUNK}
    return task


def summary(task):
    batch = task["batch"]
    entries = batch["entries"]
    return {"total": batch["total"], "prepared": len(entries),
            "queued": sum(item["state"] == "queued" for item in entries),
            "queue": batch["queue"], "start_now": batch["start_now"],
            "prompts": [{"label": item["op"]["label"], "prompt": item["op"]["settings"]["prompt"]}
                        for item in entries]}


def _character_catalog():
    people = chat_character_loras()
    return {key: {"name": (info.get("karakter") or {}).get("ad") or key,
                  "trigger": info.get("tetik") or ""}
            for key, info in people.items()}


def _resolved_character(goal, people):
    """Match installed character names, not personal hardcoded aliases.

    Ambiguous names (e.g. two installed characters sharing a name) are not forced.
    """
    matches = []
    for key, info in people.items():
        name = str(info["name"]).strip()
        stem = re.sub(r"^(?:krea2?[_-])", "", key, flags=re.I)
        stem = re.sub(r"[_-]?\d+$", "", stem).replace("_", " ")
        variants = {name, stem}
        if any(v and re.search(r"(?<!\w)" + re.escape(v.casefold()) + r"(?!\w)",
                               goal.casefold()) for v in variants):
            matches.append(key)
    return matches[0] if len(matches) == 1 else None


def _tools(people, remaining, chunk_size=CHUNK):
    fields = {
        "label": {"type": "string", "description": "Short distinctive scene title."},
        "prompt": {"type": "string", "description": "Full finished English image prompt. Be specific, coherent and original."},
        "aspect": {"type": "string", "description": "Standard aspect ratio, e.g. 3:4, 16:9, 1:1."},
    }
    if people:
        fields["person_lora"] = {"type": "string", "enum": list(people),
                                 "description": "Use the matching character from the catalog if the goal names one."}
    return [{"type": "function", "function": {
        "name": "batch_items",
        "description": "Return the next distinct image prompt(s). Save up to three at a time. "
                       "Never repeat previous scene titles or generate more than the remaining slots.",
        "parameters": {"type": "object", "properties": {
            "items": {"type": "array", "minItems": 1, "maxItems": min(chunk_size, remaining),
                      "items": {"type": "object", "properties": fields,
                                "required": ["label", "prompt", "aspect"]}}},
                       "required": ["items"]},
    }}]


def model_call(runner, task, revision, client, model_id):
    batch = task["batch"]
    entries = batch["entries"]
    remaining = batch["total"] - len(entries)
    people = _character_catalog()
    inventory = task_tools.inventory()
    models = [key for key, info in inventory["models"].items() if info["kind"] == "image"]
    if not models:
        raise ValueError("Toplu görsel üretimi için kurulu bir görsel modeli yok.")
    model = "krea" if "krea" in models else models[0]
    titles = [item["op"]["label"] for item in entries]
    profile = replace(llm.profile_for(model_id), max_reply_tokens=3072)
    system = ("You prepare professional image-generation prompts. Call batch_items exactly once, "
              "with 1–3 distinct scenes. No explanations, plans or other tools. "
              "Never repeat existing titles. Follow the requested subject and character LoRA. "
              "Keep each prompt self-contained; use the exact LoRA trigger when present. "
              "Do not add unwanted subjects.")
    user = json.dumps({"goal": task["goal"], "remaining": remaining, "total": batch["total"],
                       "model": model, "used_titles": titles[-20:],
                       "validation_feedback": batch.get("validation_feedback", ""),
                       "catalog": people, "resolved_character": _resolved_character(task["goal"], people),
                       "latest_direction": task["directions"][-1] if task["directions"] else ""},
                      ensure_ascii=False)
    messages = [{"role": "system", "content": system},
                {"role": "user", "content": user}]
    return llm.stream_chat(client, messages, profile,
                           tools=_tools(people, remaining, batch.get("chunk_size", CHUNK)),
                           tool_choice="required", timeout=min(180, max(1, task["deadline"] - time.time())),
                           should_stop=lambda: runner.stopped(task) or
                           revision != (len(task["directions"]), task.get("pinned")))


def _accept(task, reply, catalog=None):
    batch = task["batch"]
    if reply.stopped:
        return
    if getattr(reply, "looped", False):
        raise ValueError("Model tekrar döngüsüne girdi; daha kısa bir grup yeniden denenecek.")
    if not reply.tool_calls or reply.tool_calls[0]["function"].get("name") != "batch_items":
        raise ValueError("Model kullanılabilir bir toplu prompt çağrısı döndürmedi.")
    try:
        args = json.loads(reply.tool_calls[0]["function"]["arguments"] or "{}")
    except ValueError as exc:
        raise ValueError("Model eksik JSON döndürdü, son grup yeniden denenecek.") from exc
    items = args.get("items")
    remaining = batch["total"] - len(batch["entries"])
    if not isinstance(items, list) or not 1 <= len(items) <= min(batch.get("chunk_size", CHUNK), remaining):
        raise ValueError("Beklenen sayıda prompt dönmedi.")
    catalog = catalog if catalog is not None else task_tools.inventory()
    available = catalog["models"]
    model = "krea" if "krea" in available and available["krea"]["kind"] == "image" else next(
        (key for key, info in available.items() if info["kind"] == "image"), None)
    if not model:
        raise ValueError("Kurulu görsel modeli bulunamadı.")
    existing = {entry["op"]["label"].casefold() for entry in batch["entries"]}
    prompts = {entry["op"]["settings"]["prompt"].strip().casefold() for entry in batch["entries"]}
    resolved = _resolved_character(task["goal"], _character_catalog())
    prepared = []
    length_errors = []
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("Prompt girdisi nesne olmalı.")
        label = task_tools.field(item, "label", 90)
        if label.casefold() in existing:
            raise ValueError("Aynı sahne başlığı tekrarlandı.")
        existing.add(label.casefold())
        prompt = task_tools.field(item, "prompt")
        if model == "krea" and (error := image.prompt_length_error(prompt, task["goal"])):
            length_errors.append(f"{label}: {error.removeprefix('Error: ')}")
            continue
        if prompt.casefold() in prompts:
            raise ValueError("Aynı prompt tekrarlandı.")
        prompts.add(prompt.casefold())
        op = task_tools.production(task, "render_image", {
            "label": label, "model": model, "prompt": item.get("prompt"),
            "aspect": item.get("aspect"), "person_lora": resolved or item.get("person_lora")}, catalog)
        prepared.append({"op": op, "token": uuid4().hex, "state": "prepared"})
    batch["entries"].extend(prepared)
    if prepared:
        batch["errors"] = 0
    from . import tasks
    if prepared:
        tasks.event(task, f"Promptlar kaydedildi · {len(batch['entries'])}/{batch['total']}")
    if length_errors:
        raise ValueError("; ".join(length_errors))


async def advance(runner, task):
    from . import tasks
    batch = task["batch"]
    entries = batch["entries"]
    if len(entries) < batch["total"]:
        revision = (len(task["directions"]), task.get("pinned"))
        try:
            reply, _ = await runner.decide(task)
        except (OSError, RuntimeError, TimeoutError) as exc:
            batch["errors"] += 1
            if batch["errors"] >= 3:
                runner.end(task, "failed", f"Model çağrısı başarısız; kayıtlar korundu: {exc}")
            else:
                tasks.event(task, f"Model bağlantısı yeniden denenecek: {exc}")
            return
        if runner.stopped(task) or revision != (len(task["directions"]), task.get("pinned")):
            return
        task["rounds"] += 1
        try:
            catalog = await asyncio.to_thread(task_tools.inventory)
            if runner.stopped(task) or revision != (len(task["directions"]), task.get("pinned")):
                return
            _accept(task, reply, catalog)
        except (ValueError, TypeError, KeyError) as exc:
            batch["validation_feedback"] = str(exc)
            batch["errors"] += 1
            # A smaller tool output avoids repeated truncation of Qwen's response.
            batch["chunk_size"] = max(1, batch.get("chunk_size", CHUNK) - 1)
            if batch["errors"] >= 3:
                runner.end(task, "failed", f"Prompt hazırlama başarısız: {exc}")
            else:
                tasks.event(task, f"Prompt grubu yeniden denenecek: {exc}")
        else:
            batch.pop("validation_feedback", None)
        return
    if not batch["queue"]:
        runner.end(task, "completed", f"{len(entries)} prompt hazırlandı; üretim kuyruğuna eklenmedi.")
        return
    next_item = next((entry for entry in entries if entry["state"] != "queued"), None)
    if next_item is None:
        runner.end(task, "completed", f"{len(entries)} prompt hazırlandı ve kuyruğa eklendi.")
        if batch["start_now"] and state.oturum["durum"] in ("acik", "aciliyor"):
            state.oturum["bitir"] = True
        return
    # The tracking token is durably saved BEFORE calling the local queue API.
    # Repeating a submission with the same token cannot create a second queue job.
    next_item["state"] = "submitting"
    tasks.save(task)
    try:
        await task_tools.enqueue(task, dict(next_item["op"], token=next_item["token"]))
    except Exception as exc:
        batch["errors"] += 1
        if batch["errors"] >= 3:
            runner.end(task, "failed", f"Kuyruk teslimi başarısız; kayıtlar korundu: {exc}")
        else:
            tasks.event(task, f"Kuyruk teslimi tekrar denenecek: {exc}")
        return
    # A retried request can receive HTTP 200 for an existing *failed* receipt.
    # Never report that as a newly accepted queue job.
    from jobs import queue
    receipt = queue.read_tracking(next_item["token"])
    if receipt and receipt.get("hata"):
        runner.end(task, "failed", f"Kuyruk işi hata verdi: {receipt['hata']}")
        return
    next_item["state"] = "queued"
    batch["errors"] = 0
    task["used"]["generations"] += 1
    tasks.event(task, f"Kuyruğa teslim · {summary(task)['queued']}/{batch['total']}")
