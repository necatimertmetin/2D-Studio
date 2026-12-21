"""Read-only production status for saved prompt revisions, using queue receipts."""
from core import state
from jobs import queue


def snapshot(runs, receipts=None):
    receipts = receipts if receipts is not None else {}
    rows = {row["takip"]: row for row in [*state.sira, state.calisan]
            if row and row.get("draft_job") and row.get("takip")}
    result = {}
    for key, tokens in runs.items():
        tokens = list(dict.fromkeys(tokens))
        if not tokens:
            continue
        info = {"total": len(tokens), "completed": 0, "waiting": 0,
                "failed": 0, "cancelled": 0, "unknown": 0, "outputs": [], "running": None}
        for token in tokens:
            receipt = receipts.get(token)
            if receipt is None:
                receipt = queue.read_tracking(token)
                if receipt is not None:
                    receipts[token] = receipt
            if receipt is not None:
                if receipt.get("state") == "cancelled":
                    info["cancelled"] += 1
                elif receipt.get("state") == "completed" and receipt.get("cikti") and not receipt.get("hata"):
                    info["completed"] += 1
                    info["outputs"].append(receipt["cikti"])
                else:
                    info["failed"] += 1
            elif token in rows:
                row = rows[token]
                if row is state.calisan:
                    info["running"] = {"id": row["id"], "kind": "video" if row["tur"] == "zincir" else "image",
                                       "folder": row.get("is_")}
                else:
                    info["waiting"] += 1
            else:
                info["unknown"] += 1
        result[key] = info
    return result


def queue_labels():
    """Attach draft display metadata to queue rows at the status boundary."""
    from . import store

    rows = [row for row in [*state.sira, state.calisan] if row and row.get("draft_job") and row.get("takip")]
    if not rows:
        return {}
    data = store.load()
    drafts = {**data["drafts"], **data["archived_drafts"]}
    by_token = {token: drafts.get(key.split(":", 1)[0]) for key, tokens in data["draft_runs"].items() for token in tokens}
    labels = {}
    for row in rows:
        draft = by_token.get(row["takip"])
        if draft:
            labels[row["id"]] = {"draft_title": draft.get("title") or row["baslik"],
                                 "draft_description": draft.get("description") or draft.get("prompt", "")[:180]}
    return labels
