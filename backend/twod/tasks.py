"""Kalıcı 2D görevleri ve tek GPU ile çalışan otonom döngü."""
import asyncio
import json
import re
import time
from uuid import uuid4

from aiohttp import ClientConnectorError, ClientError, web

from core import state
from jobs import queue
from llm.api import get_selected_model

from . import agent, batch, context, llm, task_tools
from .prompts import read_prompt
from .storage_migration import migrate_path, normalize_task_mode


DIR = migrate_path(state.SIRA_DOSYA.parent / "zincir_twod_tasks", "zincir_{previous}_tasks")
ACTIVE = {"queued", "running"}
FINAL = {"completed", "failed", "expired", "cancelled"}
MAX_ROUNDS = 240


def save(task):
    DIR.mkdir(parents=True, exist_ok=True)
    path = DIR / f"{task['id']}.json"
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(task, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def event(task, text):
    task["events"].append({"at": time.time(), "text": text})
    save(task)


def bounded_int(body, key, default, maximum, minimum=1):
    value = body.get(key, default)
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"{key}: {minimum}–{maximum} aralığında tam sayı gerekli.")
    return value


def new_task(body):
    mode = body.get("mode")
    if mode not in ("agent", "twod"):
        raise ValueError("Agent veya 2D modunu seç.")
    goal = str(body.get("text") or "").strip()
    if (not goal and mode == "agent") or len(goal) > 5000:
        raise ValueError("En fazla 5000 karakterlik bir hedef yaz.")
    goal = goal or "Bu gece için kendi yaratıcı fikrini seç, bir sahne tasarla ve bütçeye sığan görsel çalışmayı üret."
    ids = body.get("images", [])
    if not isinstance(ids, list) or len(ids) > 8:
        raise ValueError("En fazla sekiz referans eklenebilir.")
    if any(not isinstance(i, str) or not re.fullmatch(r"[0-9a-f]{40}", i) for i in ids):
        raise ValueError("Referans kimliği geçersiz.")
    assets = {f"R{n}": {"kind": "reference", "path": i, "label": f"Referans {n}"}
              for n, i in enumerate(dict.fromkeys(ids), 1)}
    if any(not task_tools.asset_frames(asset) for asset in assets.values()):
        raise ValueError("Referans görsel bulunamadı.")
    now = time.time()
    minutes = bounded_int(body, "minutes", 120, 720)
    generations = bounded_int(body, "generations", 8, 40)
    retries = bounded_int(body, "retries", 2, 20, minimum=0)
    return {"id": uuid4().hex, "mode": mode, "goal": goal, "state": "queued", "created": now,
            "deadline": now + minutes * 60, "limits": {"minutes": minutes, "generations": generations, "retries": retries},
            "used": {"generations": 0, "retries": 0}, "rounds": 0, "assets": assets, "events": [],
            "directions": [], "reviews": [], "scenes": [], "continuity": "", "pending": None,
            "inspect": list(assets)[:2], "selected": None, "report": "", "last_result": "", "attempts": []}


def snapshot(task):
    data = {k: v for k, v in task.items() if k not in {"inspect", "attempts", "last_result", "pending", "events"}}
    data["events"] = task["events"][-30:]
    data["checkpoints"] = task.get("checkpoints", [])[-12:]
    data["reviews"] = task["reviews"][-12:]
    if task.get("mode") == "batch":
        data["batch"] = batch.summary(task)
    pending = task["pending"]
    if pending:
        x = queue.is_tracking(pending["token"])
        status = "paused" if pending.get("deferred") else "running" if x and x is state.calisan else "waiting"
        progress = None
        if status == "running" and pending["kind"] == "video":
            folder = state.ISLER / (x["is_"] or "")
            progress = [sum((folder / f"p{i:02d}" / "tamam").exists() for i in range(1, pending["cost"] + 1)), pending["cost"]]
        # Public read-only metadata for the floating task chain (no queue token or prompt payload).
        data["pending"] = {"label": pending["label"], "state": status, "progress": progress,
                           "queue_id": x["id"] if x else None, "kind": pending.get("kind"),
                           "model": pending.get("settings", {}).get("model"),
                           "source": pending.get("source"), "end_image": pending.get("end_image")}
    else:
        data["pending"] = None
    return data


class Runner:
    def __init__(self):
        self.tasks = {}
        self.active = None
        self.llm_task = None
        self.worker = None
        self.closing = False
        self.chat_pending = False

    async def start(self, _app):
        for path in sorted(DIR.glob("*.json")):
            try:
                task = json.loads(path.read_text(encoding="utf-8"))
                task["mode"] = normalize_task_mode(task.get("mode"))
            except (OSError, ValueError) as exc:
                state.write_log(f"2D görev kaydı okunamadı ({path.name}): {exc}")
                continue
            self.tasks[task["id"]] = task
        self.worker = asyncio.create_task(self.run())

    async def close(self, _app):
        self.closing = True
        self.worker.cancel()
        try:
            await self.worker
        except asyncio.CancelledError:
            pass

    def pause_for_chat(self):
        """Yield the single-GPU task decision loop for one conversational turn."""
        task = next((t for t in self.tasks.values() if t["state"] == "running" and not t["pending"]), None)
        if task is None:
            return None
        task["state"] = "paused"
        task["_chat_pause"] = True
        self.chat_pending = True
        event(task, "Sohbet için geçici olarak duraklatıldı.")
        return task["id"]

    def resume_after_chat(self, task_id):
        self.chat_pending = False
        task = self.tasks.get(task_id)
        if task and task["state"] == "paused" and task.pop("_chat_pause", False):
            task["state"] = "queued"
            event(task, "Sohbet tamamlandı; göreve dönülüyor.")

    def stopped(self, task):
        return self.closing or task["state"] != "running" or time.time() >= task["deadline"]

    async def run(self):
        while not self.closing:
            tasks = sorted(self.tasks.values(), key=lambda t: t["created"])
            for task in tasks:
                if task["state"] not in FINAL and time.time() >= task["deadline"]:
                    self.end(task, "expired", "Görevin süre bütçesi doldu.")
                if task["pending"]:
                    if task["state"] == "paused" and not task["pending"].get("deferred"):
                        queue.cancel_tracking(task["pending"]["token"], "Görev duraklatıldı.", duraklatildi=True)
                    elif task["state"] in FINAL:
                        queue.cancel_tracking(task["pending"]["token"], task["report"])
                    self.collect(task)
            task = next((t for t in tasks if t["state"] in ACTIVE), None)
            if task and not agent.is_busy() and not self.chat_pending:
                self.active = task["id"]
                if task["state"] == "queued":
                    task["state"] = "running"
                    event(task, "2D görevi aldı.")
                try:
                    if task["pending"]:
                        await self.advance(task)
                    else:
                        # Keep the GPU until the task hands it off to production or stops.
                        while not task["pending"] and not self.stopped(task):
                            await self.advance(task)
                        if task["pending"] and not self.stopped(task):
                            await self.advance(task)
                except (RuntimeError, OSError, ValueError, ClientError) as exc:
                    if not self.stopped(task):
                        self.end(task, "failed", str(exc) or type(exc).__name__)
                except Exception as exc:
                    state.write_log(f"2D görevi {task['id']}: {type(exc).__name__}: {exc}")
                    if not self.stopped(task):
                        self.end(task, "failed", f"Görev döngüsünde hata: {type(exc).__name__}")
                finally:
                    if self.llm_task == task["id"]:
                        release = task.get("mode") != "batch"
                        if release and not self.chat_pending and state.oturum["durum"] in ("aciliyor", "acik"):
                            state.oturum["bitir"] = True
                        self.llm_task = None
                    self.active = None
            await asyncio.sleep(1)

    def end(self, task, status, report):
        task.update(state=status, report=report)
        if task["pending"] and task["pending"].get("deferred"):
            task["pending"] = None
        event(task, report)
        if task["pending"]:
            queue.cancel_tracking(task["pending"]["token"], report)

    def collect(self, task):
        pending = task["pending"]
        result = queue.read_tracking(pending["token"])
        if result is None:
            return
        if result.get("duraklatildi") and task["state"] not in FINAL:
            pending.update(token=uuid4().hex, submitted=False, deferred=True)
            event(task, f"Üretim bekletildi · {pending['label']}")
            return
        path = result.get("cikti")
        error = result.get("hata")
        if pending["kind"] == "video" and path:
            folder = state.ISLER / path
            if not (folder / f"{path}.mp4").is_file() or any(
                not (folder / f"p{i:02d}" / "tamam").is_file() for i in range(1, pending["cost"] + 1)
            ):
                path = None
                error = "İstenen video parçalarının tümü tamamlanmadı."
        if path:
            asset_id = ("I" if pending["kind"] == "image" else "V") + str(len(task["attempts"]))
            task["assets"][asset_id] = {"kind": pending["kind"], "path": path, "label": pending["label"],
                                        "source": pending["source"], "model": pending["settings"]["model"]}
            comparison = pending.get("end_image") or pending.get("source")
            if pending.get("end_image"):
                task["assets"][asset_id]["end_image"] = pending["end_image"]
            task["inspect"] = [comparison, asset_id] if pending["kind"] == "video" and comparison else [asset_id]
            message = f"{asset_id} hazır · {pending['label']}"
            task["attempts"][-1]["asset"] = asset_id
        else:
            message = f"{pending['label']} tamamlanamadı · {error or 'Kuyruk çıktı döndürmedi.'}"
            task["attempts"][-1]["error"] = (error or "Kuyruk çıktı döndürmedi.")[:650]
        task["last_result"] = message
        task["pending"] = None
        event(task, message)

    async def advance(self, task):
        if task["mode"] == "batch":
            await batch.advance(self, task)
            return
        pending = task["pending"]
        if pending:
            if pending.pop("deferred", False):
                save(task)
            if queue.is_tracking(pending["token"]):
                return
            if pending.get("submitted"):
                queue.write_tracking(pending["token"], hata="İş kuyruktan çıkarıldı.")
                self.collect(task)
                return
            try:
                await task_tools.enqueue(task, pending)
                pending["submitted"] = True
                event(task, f"Kuyruğa eklendi · {pending['label']}")
            except ClientConnectorError:
                # Restore may run before aiohttp finishes binding the local production endpoint.
                return
            except (OSError, RuntimeError, ValueError, ClientError) as exc:
                if not queue.is_tracking(pending["token"]) and not queue.read_tracking(pending["token"]):
                    queue.write_tracking(pending["token"], hata=str(exc))
                else:
                    pending["submitted"] = True
                    save(task)
            return
        if task["rounds"] >= MAX_ROUNDS:
            self.end(task, "failed", "Karar turu bütçesi doldu.")
            return
        revision = (len(task["directions"]), task.get("pinned"))
        reply, seen = await self.decide(task)
        if self.stopped(task) or revision != (len(task["directions"]), task.get("pinned")):
            return
        task["rounds"] += 1
        if not reply.tool_calls:
            task["last_result"] = ("Tekrar döngüsü kesildi. Bir sonraki adım için tek bir araç çağır." if reply.looped else
                                   "Araç çağrısı gelmedi. Bir sonraki adım için tek bir araç çağır.")
            task["empty"] = task.get("empty", 0) + 1
            if task["empty"] >= 3:
                self.end(task, "failed", "Seçili 2D modeli üç turda kullanılabilir araç çağrısı döndürmedi.")
            else:
                save(task)
            return
        task["empty"] = 0
        call = reply.tool_calls[0]["function"]
        try:
            args = json.loads(call["arguments"] or "{}")
            if not isinstance(args, dict):
                raise ValueError("Araç parametreleri nesne olmalı.")
            catalog = None
            if call["name"] in ("render_image", "render_video"):
                catalog = await asyncio.to_thread(task_tools.inventory)
                if self.stopped(task) or revision != (len(task["directions"]), task.get("pinned")):
                    return
            self.execute(task, call["name"], args, seen, catalog)
            if task.pop("tool_errors", None):
                save(task)
        except (ValueError, TypeError, OSError) as exc:
            task["last_result"] = str(exc)[:500]
            task["tool_errors"] = task.get("tool_errors", 0) + 1
            if task["tool_errors"] >= 5:
                self.end(task, "failed", f"2D art arda beş araç hatası aldı. Son hata · {task['last_result']}")
            else:
                event(task, f"Araç adımı · {task['last_result']}")

    async def decide(self, task):
        while (state.cpu_calisan or state.oturum["durum"] == "kapaniyor" or
               (state.oturum["durum"] == "acik" and state.oturum["bitir"])) and not self.stopped(task):
            await asyncio.sleep(1)
        if self.stopped(task):
            return llm.Reply(stopped=True), []
        session_job = None
        self.llm_task = task["id"]
        if state.oturum["durum"] is None:
            session_job = queue.enqueue_job("qwen", "2D görevi · karar turu", queue.start_session)
            state.oturum.update(durum="sirada", hata=None)
            event(task, "2D için GPU sırası bekleniyor.")
        try:
            while state.oturum["durum"] != "acik":
                if self.stopped(task):
                    return llm.Reply(stopped=True), []
                if state.oturum["durum"] is None:
                    raise RuntimeError(state.oturum["hata"] or "2D GPU oturumu açılamadı.")
                if state.oturum["durum"] == "sirada" and not any(x["tur"] == "qwen" for x in state.sira):
                    state.oturum["durum"] = None
                    raise RuntimeError("2D GPU oturumu kuyruktan çıkarıldı.")
                await asyncio.sleep(1)
            event(task, "2D bir sonraki adımı değerlendiriyor.")
            revision = (len(task["directions"]), task.get("pinned"))
            return await asyncio.to_thread(self.model_call, task, revision)
        finally:
            queued = next((x for x in state.sira if x["id"] == session_job), None)
            if queued:
                state.sira.remove(queued)
                queue.save_queue()
                if not any(x["tur"] == "qwen" for x in state.sira):
                    state.oturum["durum"] = None

    def model_call(self, task, revision):
        with state.cevirici_kilit:
            client = state.cevirici
            if not client or not client.gpu or self.stopped(task):
                return llm.Reply(stopped=True), []
            model_id = client.llm or get_selected_model()
            state.oturum["son"] = time.time()
            if task["mode"] == "batch":
                return batch.model_call(self, task, revision, client, model_id), []
            assets = {key: {"kind": a["kind"], "label": a["label"][:65], "source": a.get("source")}
                      for key, a in task["assets"].items()}
            memory = {"mode": task["mode"], "goal": task["goal"], "assets": assets,
                      "selected": task["selected"], "used": task["used"], "limits": task["limits"],
                      "pinned_by_user": task.get("pinned"),
                      "latest_checkpoint": (task.get("checkpoints") or [None])[-1],
                      "remaining_minutes": round(max(0, task["deadline"] - time.time()) / 60, 1),
                      "last_result": task["last_result"], "vision": agent._model_can_see(model_id),
                      "latest_direction": task["directions"][-1] if task["directions"] else ""}
            system = read_prompt("task") + "\n\n" + agent._system_text()
            profile = llm.profile_for(model_id)
            parts, seen = task_tools.vision_parts(task["assets"], task["inspect"]) if memory["vision"] else ([], [])
            details = (
                ("earlier_directions", [note[:1000] for note in task["directions"][-3:-1]]),
                ("continuity", task["continuity"][:1000]),
                ("recent_attempts", task["attempts"][-2:]),
                ("reviews", task["reviews"][-3:]),
                ("scenes", [scene[:250] for scene in task["scenes"]]),
            )
            catalog = json.dumps(task_tools.inventory(), ensure_ascii=False)
            fixed = catalog + system + json.dumps(task_tools.TOOLS)
            budget = profile.context - profile.max_reply_tokens - context._content_tokens(parts) - context.estimate_tokens(fixed) - 512
            for key, value in details:
                proposed = dict(memory, **{key: value})
                if context.estimate_tokens(json.dumps(proposed, ensure_ascii=False)) <= budget:
                    memory = proposed
            summary = json.dumps(memory, ensure_ascii=False)
            text = f"Task memory:\n{summary}\n\nInstalled catalog:\n{catalog}\n\nActually visible in this turn: {seen}"
            content = [{"type": "text", "text": text}, *parts] if parts else text
            messages = [{"role": "system", "content": system}, {"role": "user", "content": content}]
            return llm.stream_chat(client, messages, profile, tools=task_tools.TOOLS, tool_choice="required",
                                   should_stop=lambda: self.stopped(task) or revision != (len(task["directions"]), task.get("pinned")),
                                   timeout=min(180, max(1, task["deadline"] - time.time()))), seen

    def execute(self, task, name, args, seen, catalog=None):
        if name == "plan":
            scenes = args.get("scenes")
            if not isinstance(scenes, list) or not 1 <= len(scenes) <= 12:
                raise ValueError("1–12 storyboard sahnesi gerekli.")
            task["scenes"] = [task_tools.field({"scene": item}, "scene", 500) for item in scenes]
            task["continuity"] = str(args.get("continuity") or "")[:1500]
            task["last_result"] = "Storyboard kaydedildi."
        elif name == "checkpoint":
            point = {key: task_tools.field(args, key, 450) for key in ("decision", "reason", "next_action")}
            checkpoints = task.setdefault("checkpoints", [])
            if checkpoints and checkpoints[-1] == point:
                raise ValueError("Bu karar zaten kayıtlı. Sıradaki adımı uygula.")
            checkpoints.append(point)
            task["last_result"] = f"Yönetmen kararı · {point['decision']}"
        elif name == "inspect":
            if not valid_ids(args.get("ids"), task["assets"]):
                raise ValueError("Göreve ait 1–2 görsel veya video kimliği gerekli.")
            task["inspect"] = args["ids"]
            task["last_result"] = "Seçilen kareler bir sonraki karar turunda gönderilecek."
        elif name == "review":
            ids = args.get("ids")
            if not valid_ids(ids, seen) or (args.get("best") is not None and args["best"] not in ids):
                raise ValueError("Yalnızca bu turda gerçekten görülen kareler değerlendirilebilir.")
            note = task_tools.field(args, "observations", 1000)
            change = task_tools.field(args, "next_change", 500) if args.get("next_change") else ""
            task["reviews"].append({"ids": ids, "observations": note, "best": args.get("best"), "next_change": change})
            if args.get("best"):
                task["selected"] = args["best"]
            task["inspect"] = []
            task["last_result"] = f"Görsel değerlendirme · {', '.join(ids)}"
        elif name in ("render_image", "render_video"):
            op = task_tools.production(task, name, args, catalog)
            slot = f"{op['kind']}:{op['label'].casefold()}"
            retry = args.get("retry") is True or any(attempt["slot"] == slot for attempt in task["attempts"])
            if task["used"]["generations"] + op["cost"] > task["limits"]["generations"]:
                raise ValueError("Üretim bütçesi yetersiz. Var olan çıktılarla görevi sonuçlandır.")
            if retry and task["used"]["retries"] >= task["limits"]["retries"]:
                raise ValueError("Tekrar bütçesi doldu. Var olan çıktılarla görevi sonuçlandır.")
            task["used"]["generations"] += op["cost"]
            task["used"]["retries"] += int(retry)
            prompt = op["settings"].get("prompt") or "\n".join(p["en"] for p in op["settings"]["parcalar"])
            task["attempts"].append({"slot": slot, "model": op["settings"]["model"],
                                     "source": op["source"], "prompt": prompt[:1500]})
            task["pending"] = dict(op, token=uuid4().hex)
            task["last_result"] = f"Üretim hazırlanıyor · {op['label']}"
        elif name == "finish":
            terminal = "failed" if task["attempts"] and not any("asset" in a for a in task["attempts"]) else "completed"
            self.end(task, terminal, task_tools.field(args, "report", 3500))
            return
        else:
            raise ValueError("Bu araç görev modunda yok.")
        event(task, task["last_result"])


def valid_ids(ids, available):
    return isinstance(ids, list) and 1 <= len(ids) <= 2 and all(isinstance(i, str) and i in available for i in ids)


RUNNER = web.AppKey("twod_tasks", Runner)


async def list_tasks(request):
    tasks = request.app[RUNNER].tasks.values()
    recent = sorted(tasks, key=lambda t: (t["state"] not in FINAL, t["created"]), reverse=True)
    return web.json_response({"tasks": [snapshot(t) for t in recent[:30]]}, headers={"Cache-Control": "no-store"})


async def mutate(request):
    origin = request.headers.get("Origin")
    if origin and origin not in (f"http://{request.host}", f"https://{request.host}"):
        raise web.HTTPForbidden()
    if request.content_type != "application/json":
        return state.error_response("JSON gövdesi gerekli.", 415)
    runner = request.app[RUNNER]
    try:
        body = await request.json()
        if not isinstance(body, dict):
            raise ValueError("Görev isteği bir nesne olmalı.")
        task_id = request.match_info.get("id")
        if task_id is None:
            task = new_task(body)
            event(task, "Görev sıraya alındı.")
            runner.tasks[task["id"]] = task
            return web.json_response(snapshot(task), status=201)
        task = runner.tasks.get(task_id)
        if not task:
            return state.error_response("Görev bulunamadı.", 404)
        action = body.get("action")
        if action == "delete":
            if task["state"] not in FINAL:
                return state.error_response("Yalnızca sona eren görevler silinebilir.", 409)
            if runner.active == task_id or task["pending"]:
                return state.error_response("Görev kapanıyor. Üretim tamamlanınca tekrar dene.", 409)
            (DIR / f"{task_id}.json").unlink(missing_ok=True)
            del runner.tasks[task_id]
            return web.json_response({"deleted": task_id})
        if task["state"] in FINAL or time.time() >= task["deadline"]:
            return state.error_response("Bu görev artık değiştirilemez.", 409)
        if action == "pause" and task["state"] in ACTIVE:
            task.pop("_chat_pause", None)
            task["state"] = "paused"
            event(task, "Görev duraklatıldı.")
            if task["pending"] and not task["pending"].get("deferred"):
                queue.cancel_tracking(task["pending"]["token"], "Üretim başlamadan görev duraklatıldı.", duraklatildi=True)
        elif action == "resume" and task["state"] == "paused":
            task.pop("_chat_pause", None)
            task["state"] = "queued"
            event(task, "Görev devam etmek üzere sıraya alındı.")
        elif action == "cancel":
            task.pop("_chat_pause", None)
            runner.end(task, "cancelled", "Görev iptal edildi.")
        elif action == "direct":
            note = task_tools.field(body, "text", 2000)
            task["directions"].append(note)
            task.pop("tool_errors", None)
            event(task, f"Yönlendirme · {note}")
        elif action == "pin":
            asset_id = body.get("asset")
            if asset_id is not None and (not isinstance(asset_id, str) or asset_id not in task["assets"]):
                raise ValueError("Göreve ait bir çıktı veya referans seç.")
            task["pinned"] = asset_id
            event(task, f"Kaynak sabitlendi · {asset_id}" if asset_id else "Sabit kaynak kaldırıldı.")
        else:
            return state.error_response("Bu durumda işlem uygulanamaz.", 409)
        return web.json_response(snapshot(task))
    except ValueError as exc:
        return state.error_response(str(exc))


def setup(app):
    runner = app[RUNNER] = Runner()
    app.on_startup.append(runner.start)
    app.on_shutdown.append(runner.close)
    app.add_routes([web.get("/api/twod/tasks", list_tasks), web.post("/api/twod/tasks", mutate),
                    web.post("/api/twod/tasks/{id}", mutate)])
