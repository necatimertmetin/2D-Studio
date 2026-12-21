"""Chat-facing tools for persistent creative tasks. No separate intent model call."""
import json
import time

from . import task_tools

NAMES = {"start_task", "start_batch", "task_status", "direct_task", "control_task"}


def _tool(name, description, properties, required=()):
    return task_tools.tool(name, description, properties, list(required))


def definitions():
    string = {"type": "string"}
    return [
        _tool("start_task", "Start a persistent creative production needing planning/evaluation, NOT bulk prompt writing. For 5–40 distinct prompts use start_batch instead. Do not start for brainstorming. Default budget: 8 generations / 120 minutes.",
              {"goal": string, "creative_freedom": {"type": "boolean"},
               "minutes": {"type": "integer", "minimum": 1, "maximum": 720},
               "generations": {"type": "integer", "minimum": 1, "maximum": 40},
               "retries": {"type": "integer", "minimum": 0, "maximum": 20}}, ["goal"]),
        _tool("start_batch", "For explicit large requests (5–40 distinct image prompts, especially '10/20 prompts, add to queue and start'). Creates one durable task that writes prompts in batches of up to 3, checkpoints each batch, then queues each once. No extra chat planning turns. If queue is omitted, ONLY prompts are written; set start_now only for an explicit immediate-start request. Do not use start_task for bulk prompt writing.",
              {"goal": string, "count": {"type": "integer", "minimum": 5, "maximum": 40},
               "queue": {"type": "boolean"}, "start_now": {"type": "boolean"},
               "minutes": {"type": "integer", "minimum": 1, "maximum": 720}}, ["goal", "count"]),
        _tool("task_status", "Read active/recent task status. Use for questions about an existing task, without changing it.", {}),
        _tool("direct_task", "Add an explicit correction or instruction to an existing task. Do not use for questions or casual chat.",
              {"instruction": string, "task_id": string}, ["instruction"]),
        _tool("control_task", "Pause, resume or cancel an existing task only when the user explicitly requests it.",
              {"action": {"type": "string", "enum": ["pause", "resume", "cancel"]}, "task_id": string}, ["action"]),
    ]


async def run(name, args, turn):
    from . import tasks
    runner = turn.get("runner")
    if runner is None:
        return "Error: task manager is unavailable.", None
    if name == "task_status":
        recent = sorted(runner.tasks.values(), key=lambda t: t["created"], reverse=True)[:3]
        data = [{"id": t["id"], "goal": t["goal"][:180], "state": t["state"],
                 "latest": t["events"][-1]["text"] if t["events"] else "",
                 "pending": t["pending"]["label"] if t["pending"] else None} for t in recent]
        return json.dumps(data, ensure_ascii=False), None
    if name == "start_batch":
        from . import batch
        for previous in runner.tasks.values():
            if (previous.get("mode") == "batch" and previous["state"] in {"queued", "running", "paused"}
                    and previous["goal"] == args.get("goal")
                    and previous["batch"]["total"] == args.get("count")):
                return f"Existing batch task: {previous['id']}. No duplicate task created.", None
        task = batch.new_batch(args.get("goal"), args.get("count"),
                               queue=args.get("queue") is True or args.get("start_now") is True,
                               start_now=args.get("start_now") is True,
                               minutes=args.get("minutes", 360))
        tasks.event(task, "Toplu prompt görevi oluşturuldu.")
        runner.tasks[task["id"]] = task
        return (f"Batch task {task['id']} started, {task['batch']['total']} distinct prompts. "
                "Prompts will be checkpointed and only then queued. Track its progress in the task card.",
                f"Toplu görev · {task['batch']['total']} prompt")
    if name == "start_task":
        goal = str(args.get("goal") or "").strip()
        if not goal:
            return "Error: a specific production goal is required.", None
        body = {"mode": "twod" if args.get("creative_freedom") else "agent",
                "text": goal, "images": turn.get("attached_images", [])}
        for key in ("minutes", "generations", "retries"):
            if key in args:
                body[key] = args[key]
        task = tasks.new_task(body)
        tasks.event(task, "Sohbetten görev başlatıldı.")
        runner.tasks[task["id"]] = task
        return f"Task started: {task['id']}. Goal: {task['goal'][:180]}", f"Görev başlatıldı · {task['goal'][:90]}"
    task_id = str(args.get("task_id") or "")
    task = runner.tasks.get(task_id) if task_id else next(
        (t for t in sorted(runner.tasks.values(), key=lambda t: t["created"], reverse=True)
         if t["state"] in {"running", "queued", "paused"}), None)
    if task is None and name == "control_task" and args.get("action") == "resume":
        task = next((t for t in sorted(runner.tasks.values(), key=lambda t: t["created"], reverse=True)
                     if t.get("mode") == "batch" and t["state"] in {"failed", "expired"}), None)
    if task is None:
        return "Error: no active task.", None
    if name == "direct_task":
        instruction = str(args.get("instruction") or "").strip()[:2000]
        if not instruction:
            return "Error: instruction is empty.", None
        if task["state"] not in {"running", "queued", "paused"}:
            return "Error: task is already finished.", None
        task["directions"].append(instruction)
        tasks.event(task, f"Yönlendirme · {instruction}")
        return f"Task {task['id']} updated.", f"Görev yönlendirildi · {instruction[:90]}"
    if name == "control_task":
        action = args.get("action")
        if action == "cancel" and task["state"] not in tasks.FINAL:
            task.pop("_chat_pause", None)
            runner.end(task, "cancelled", "Kullanıcı tarafından iptal edildi.")
        elif action == "pause" and task["state"] in {"running", "queued"}:
            task.pop("_chat_pause", None)
            task["state"] = "paused"
            tasks.event(task, "Kullanıcı tarafından duraklatıldı.")
        elif action == "resume" and task.get("mode") == "batch" and task["state"] in {"failed", "expired"}:
            task["state"] = "queued"
            task["deadline"] = time.time() + task["limits"]["minutes"] * 60
            task["batch"]["errors"] = 0
            tasks.event(task, "Toplu görev kayıtlı ilerlemeden yeniden başlatıldı.")
        elif action == "resume" and task["state"] == "paused":
            task.pop("_chat_pause", None)
            task["state"] = "queued"
            tasks.event(task, "Kullanıcı tarafından devam ettirildi.")
        else:
            return "Error: operation is not valid for current task state.", None
        return f"Task {task['id']}: {action} accepted.", f"Görev · {action}"
    return "Error: unknown task tool.", None
