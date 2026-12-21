"""2D'nin tek LLM istemcisi: llama-server'a akisli sohbet cagrisi ve model profilleri.

Sunucuyu cevirici.Cevirici acar (model secimi user/zincir_llm.json). Burada yalniz istek atilir;
modele ozel ayarlar (sicaklik, chat template parametreleri) profilden gelir.
"""
import json
import re
import urllib.request
from dataclasses import dataclass, field


@dataclass(frozen=True)
class ModelProfile:
    # cevirici GPU'da -c 16384 ile aciyor; baglam butcesi buna gore
    context: int = 16384
    temperature: float = 0.7
    dry_multiplier: float = 0.0
    max_reply_tokens: int = 1500
    template_kwargs: dict = field(default_factory=dict)


# Anahtarlar cevirici.LLM_MODELLER ile ayni
PROFILES = {
    "qwen": ModelProfile(temperature=0.6, dry_multiplier=0.8, max_reply_tokens=3072, template_kwargs={"enable_thinking": True}),
    "qwen38h": ModelProfile(temperature=0.6, dry_multiplier=0.8, max_reply_tokens=3072, template_kwargs={"enable_thinking": True}),
    "qwen4": ModelProfile(temperature=0.6, dry_multiplier=0.8, max_reply_tokens=3072, template_kwargs={"enable_thinking": True}),
    "qwen4_uncensored": ModelProfile(temperature=0.6, dry_multiplier=0.8, max_reply_tokens=3072, template_kwargs={"enable_thinking": True}),
    "qwen4_hc_iq2": ModelProfile(temperature=0.6, dry_multiplier=0.8, max_reply_tokens=3072, template_kwargs={"enable_thinking": True}),
}


def profile_for(model_id):
    return PROFILES.get(model_id, ModelProfile())


@dataclass
class Reply:
    text: str = ""
    tool_calls: list = field(default_factory=list)
    finish_reason: str | None = None
    stopped: bool = False
    looped: bool = False
    usage: dict = field(default_factory=dict)
    reasoning_chars: int = 0


def _without_thinking(text):
    # Dusunme kapali olsa da bazi modeller <think> blogu ya da tek </think> birakiyor
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    return text.split("</think>")[-1].strip()


def _merge_tool_call(calls, delta):
    """Akista parca parca gelen arac cagrisini index'e gore birlestirir."""
    index = delta.get("index", 0)
    while len(calls) <= index:
        calls.append({"id": "", "type": "function", "function": {"name": "", "arguments": ""}})
    call = calls[index]
    call["id"] = delta.get("id") or call["id"]
    function = delta.get("function") or {}
    call["function"]["name"] += function.get("name") or ""
    call["function"]["arguments"] += function.get("arguments") or ""


def _request_body(messages, profile, tools, tool_choice="auto"):
    body = {
        "messages": messages,
        "temperature": profile.temperature,
        "max_tokens": profile.max_reply_tokens,
        "stream": True,
        "stream_options": {"include_usage": True},
        "return_progress": True,
    }
    if profile.template_kwargs:
        body["chat_template_kwargs"] = profile.template_kwargs
    if profile.dry_multiplier:
        body.update(dry_multiplier=profile.dry_multiplier, dry_base=1.75, dry_allowed_length=4)
    if tools:
        body["tools"] = tools
        # "required": llama-server ciktiyi grammar ile arac cagrisina kisitlar (Nete bak dugmesi)
        body["tool_choice"] = tool_choice
    return json.dumps(body).encode()


class _RepetitionGuard:
    def __init__(self):
        self.tail = ""
        self.pending = 0

    def feed(self, text):
        self.tail = (self.tail + text)[-4096:]
        self.pending += len(text)
        if self.pending < 32:
            return False
        self.pending = 0
        words = re.findall(r"\w+(?:['’]\w+)?", self.tail.casefold())[-72:]
        for width in range(1, min(24, len(words) // 3) + 1):
            block = words[-width:]
            if sum(map(len, block)) * 3 >= 60 and words[-3 * width:-2 * width] == block and words[-2 * width:-width] == block:
                return True
        return False


def _stream_events(response):
    for raw_line in response:
        line = raw_line.decode("utf-8", "replace").strip()
        if not line.startswith("data:") or line == "data: [DONE]":
            continue
        try:
            yield json.loads(line[5:])
        except (ValueError, KeyError, IndexError, TypeError):
            continue


def stream_chat(client, messages, profile, tools=None, on_text=None, should_stop=None, tool_choice="auto", on_thought=None, timeout=900, on_progress=None):
    """Akisli cagri. on_text(o ana kadar yazilan metin) canli gosterim icin; should_stop() True olursa akis kesilir."""
    client._start_server()
    request = urllib.request.Request(
        f"http://127.0.0.1:{client.port}/v1/chat/completions",
        data=_request_body(messages, profile, tools, tool_choice),
        headers={"Content-Type": "application/json"},
    )
    reply = Reply()
    guards = {}

    def repeats(channel, text):
        if not isinstance(text, str) or not text:
            return False
        if channel not in guards:
            guards[channel] = _RepetitionGuard()
        return guards[channel].feed(text)

    with urllib.request.urlopen(request, timeout=timeout) as response:
        for event in _stream_events(response):
            if on_progress and (progress := event.get("prompt_progress")):
                on_progress(progress)
            if isinstance(event.get("usage"), dict):
                reply.usage.update(event["usage"])
            choices = event.get("choices")
            if not choices:
                if should_stop and should_stop():
                    reply.stopped = True
                    break
                continue
            choice = choices[0]
            delta = choice.get("delta") or {}
            thought = delta.get("reasoning_content") or delta.get("reasoning")
            calls = delta.get("tool_calls") or []
            if (repeats("thought", thought) or repeats("text", delta.get("content")) or any(
                    repeats(("tool", call.get("index", 0)), (call.get("function") or {}).get("arguments")) for call in calls)):
                # A truncated tool call must never be executed.
                reply.looped = True
                reply.text = ""
                reply.tool_calls.clear()
                break
            if isinstance(thought, str) and thought:
                reply.reasoning_chars += len(thought)
                if on_thought:
                    on_thought(thought)
            if delta.get("content"):
                reply.text += delta["content"]
                if on_text:
                    on_text(reply.text)
            for call_delta in calls:
                _merge_tool_call(reply.tool_calls, call_delta)
            reply.finish_reason = choice.get("finish_reason") or reply.finish_reason
            if should_stop and should_stop():
                reply.stopped = True
                break
    reply.text = _without_thinking(reply.text)
    return reply
