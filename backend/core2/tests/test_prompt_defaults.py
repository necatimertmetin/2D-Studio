"""Clean checkout prompt defaults never override private editable local prompts."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from twod import prompts  # noqa: E402


def test_shipped_defaults_cover_every_active_agent_prompt():
    defaults = json.loads(prompts._DEFAULTS.read_text(encoding="utf-8"))
    required = {
        "personality", "identity", "chat", "agent", "creative", "image", "image_adult",
        "video", "video_adult", "video_creative", "draft_workflow", "task",
    }
    assert required <= set(defaults)
    for name in required:
        assert isinstance(defaults[name], str)
        assert defaults[name].strip()


def test_missing_local_file_uses_shipped_default(tmp_path, monkeypatch):
    monkeypatch.setattr(prompts, "_DIRECTORY", tmp_path)
    defaults = json.loads(prompts._DEFAULTS.read_text(encoding="utf-8"))
    assert prompts.read_prompt("personality") == defaults["personality"]
    assert prompts.read_prompt("video").startswith(defaults["video"])


def test_local_prompt_overrides_default(tmp_path, monkeypatch):
    (tmp_path / "chat.md").write_text("Local chat instructions", encoding="utf-8")
    (tmp_path / "personality.md").write_text("Local personality", encoding="utf-8")
    (tmp_path / "identity.md").write_text("Local visual identity", encoding="utf-8")
    monkeypatch.setattr(prompts, "_DIRECTORY", tmp_path)
    result = prompts.read_prompt("chat")
    assert result.startswith(
        "Local personality\n\nLocal visual identity\n\nLocal chat instructions\n\n"
    )
    assert "Production language rule:" in result


def test_unknown_prompt_fails_explicitly():
    import pytest

    with pytest.raises(FileNotFoundError, match="Missing 2D Studio prompt"):
        prompts.read_prompt("a_prompt_that_does_not_exist")
