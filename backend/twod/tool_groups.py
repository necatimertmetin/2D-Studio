"""Compact tool discovery for requests without a narrow route."""

GROUPS = {
    "image": {"save_image_prompt", "queue_image", "find_image_loras", "configure_image_loras",
              "read_draft", "draft_status", "release_gpu_for_queue"},
    "video": {"save_video_prompt", "queue_video", "read_draft", "draft_status", "release_gpu_for_queue"},
    "audio": {"save_audio_prompt", "queue_audio", "liked_music", "read_draft", "draft_status", "release_gpu_for_queue"},
    "web": {"web_search", "open_page", "image_search"},
    "files": {"list_files", "view_file"},
    "drafts": {"read_draft", "draft_status", "queue_image", "queue_video", "queue_audio", "release_gpu_for_queue"},
    "tasks": {"start_task", "start_batch", "task_status", "direct_task", "control_task"},
    "music": {"liked_music", "save_audio_prompt", "queue_audio"},
}

SELECT = {
    "type": "function",
    "function": {
        "name": "select_tool_groups",
        "description": "Open tool groups for this turn. Image, video, audio production; web search; "
                       "local files; drafts and queue; persistent tasks; music library. "
                       "Select multiple groups when needed. You may also answer chat directly.",
        "parameters": {"type": "object", "properties": {
            "groups": {"type": "array", "items": {"type": "string", "enum": list(GROUPS)},
                       "minItems": 1, "uniqueItems": True}},
            "required": ["groups"]},
    },
}


def select(args, turn):
    groups = args.get("groups")
    if not isinstance(groups, list) or not groups or any(not isinstance(g, str) or g not in GROUPS for g in groups):
        return "Error: choose one or more listed tool groups.", None
    if turn.get("tool_groups") is None:
        return "Error: tool group selection is unavailable on this route.", None
    turn["tool_groups"].update(groups)
    if "guides" in turn:
        turn["guides"].update(set(groups) & {"image", "video", "audio"})
    return "Opened tool groups: " + ", ".join(sorted(turn["tool_groups"])), None


def filter_definitions(definitions, groups):
    if groups is None:
        return definitions
    names = {"update_memory"}
    for group in groups:
        names.update(GROUPS[group])
    return [tool for tool in definitions if tool["function"]["name"] in names] + [SELECT]
