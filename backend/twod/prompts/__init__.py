"""Load local editable Studio prompts with safe, public first-run defaults."""

import json
from pathlib import Path

_DIRECTORY = Path(__file__).resolve().parent
_DEFAULTS = _DIRECTORY / "defaults.json"


def read_prompt(name, *, standalone=True, include_identity=True, include_language_rule=True):
    # Existing local Markdown overrides always win, without changing their contents.
    # Defaults are shipped separately so a clean checkout does not depend on
    # untracked personal prompts.
    local = _DIRECTORY / "local" / f"{name}.md"
    tracked = _DIRECTORY / f"{name}.md"
    if local.is_file() or tracked.is_file():
        prompt = (local if local.is_file() else tracked).read_text(encoding="utf-8")
    else:
        defaults = json.loads(_DEFAULTS.read_text(encoding="utf-8"))
        if name not in defaults:
            raise FileNotFoundError(f"Missing 2D Studio prompt: {name}")
        prompt = defaults[name]
    if include_language_rule and name in {"chat", "agent", "image", "video", "video_creative", "creative"}:
        prompt += (
            "\n\nProduction language rule: converse in the user's language, but write all "
            "image and video generation prompts and tool prompt fields in English. "
            "Only requested spoken dialogue, visible inscriptions, names and exact LoRA triggers "
            "retain their original language. This also applies to revisions and regional prompts."
        )
    if name == "video":
        prompt += (
            "\nDescribe a coherent progression from the reference frame through the final pose. "
            "Use concrete visible motion, physical cause and effect, framing and camera behavior. "
            "Preserve identity and scene continuity. Avoid repetitive wording and unnecessary cuts. "
            "Describe synchronized environmental sound in English; use N/A for absent music."
        )
    if name in {"chat", "agent"}:
        identity = "\n\n" + read_prompt("identity").rstrip() if include_identity else ""
        return read_prompt("personality").rstrip() + identity + "\n\n" + prompt
    if standalone and name in {"image", "video", "creative", "video_creative"}:
        prompt += "\n\n" + read_prompt("identity").rstrip()
    return prompt
