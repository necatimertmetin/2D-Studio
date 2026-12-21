type Sound = "links" | "tension";
let context: AudioContext | undefined;
const buffers: Partial<Record<Sound, AudioBuffer>> = {};
const loading: Partial<Record<Sound, Promise<void>>> = {};
let lastPlayed = -Infinity;

function loadSound(ctx: AudioContext, sound: Sound) {
  if (buffers[sound] || loading[sound]) return;
  const file = sound === "links" ? "chain-slide.ogg" : "chain-tension.ogg";
  loading[sound] = fetch(`${import.meta.env.BASE_URL}audio/${file}`)
    .then(r => { if (!r.ok) throw new Error("Audio unavailable"); return r.arrayBuffer(); })
    .then(data => ctx.decodeAudioData(data))
    .then(buffer => { buffers[sound] = buffer; })
    .catch(() => {})
    .finally(() => { delete loading[sound]; });
}

export function unlockNoticeSound() {
  try {
    context ??= new AudioContext();
    if (context.state === "suspended") void context.resume().catch(() => {});
    loadSound(context, "links");
    loadSound(context, "tension");
  } catch { /* audio unavailable */ }
}

export function playNoticeSound(sound: Sound) {
  if (!context || context.state !== "running" || document.hidden || !buffers[sound]) return;
  if (context.currentTime - lastPlayed < 0.12) return;
  try {
    const source = context.createBufferSource();
    source.buffer = buffers[sound]!;
    source.playbackRate.value = 0.94 + Math.random() * 0.1;
    const gain = context.createGain();
    gain.gain.value = sound === "links" ? 0.55 : 0.6;
    source.connect(gain).connect(context.destination);
    source.onended = () => { source.disconnect(); gain.disconnect(); };
    lastPlayed = context.currentTime;
    source.start();
  } catch { /* sound must never interrupt notifications */ }
}
