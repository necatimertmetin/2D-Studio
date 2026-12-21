from .translator import translate


class TranslatePrompt:
    """Translate movement descriptions into English prompts with local Qwen."""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "metin": ("STRING", {"forceInput": True}),
            "aktif": ("BOOLEAN", {"default": True, "label_on": "Translate", "label_off": "Keep original"}),
        }}

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("prompt",)
    FUNCTION = "run"
    CATEGORY = "utils/text"
    OUTPUT_NODE = True

    def run(self, **inputs):
        text = inputs["metin"]
        result = translate(text) if inputs["aktif"] else text
        return {"ui": {"text": [result]}, "result": (result,)}


NODE_CLASS_MAPPINGS = {"PromptCevir": TranslatePrompt}
NODE_DISPLAY_NAME_MAPPINGS = {"PromptCevir": "Translate Prompt (Local Qwen)"}
