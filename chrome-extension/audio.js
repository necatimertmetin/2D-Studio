const audio = new Audio();
let tracks = [], index = 0, base = "", volume = .7, handoffId;
function updateIndicator() {
  const track = tracks[index];
  void chrome.runtime.sendMessage({
    target: "background", command: "indicator",
    playing: !audio.paused, name: track?.name || ""
  }).catch(() => {});
}
for (const event of ["playing", "pause", "ended", "error"]) audio.addEventListener(event, updateIndicator);
function state() {
  return { tracks, index, playing: !audio.paused, volume, position: audio.currentTime || 0,
    duration: Number.isFinite(audio.duration) ? audio.duration : Number(tracks[index]?.seconds) || 0 };
}
function trackUrl(path) { return base + "/studio-audio/" + path.split("/").map(encodeURIComponent).join("/"); }
async function loadGallery(server) {
  const response = await fetch(server + "/api/ses-galeri", { signal: AbortSignal.timeout(15000) });
  if (!response.ok) throw new Error("Ses galerisi alınamadı.");
  const items = await response.json();
  if (!Array.isArray(items)) throw new Error("Ses galerisi geçersiz.");
  return items;
}
async function load(play, position = 0) {
  if (!tracks.length) return;
  audio.src = trackUrl(tracks[index].path);
  audio.volume = volume;
  if (position > 0) audio.currentTime = position;
  if (play) {
    let timer;
    try {
      await Promise.race([
        audio.play(),
        new Promise((_, reject) => {
          timer = setTimeout(() => reject(new Error(
            "Ses yükleme zaman aşımı (readyState=" + audio.readyState +
            ", networkState=" + audio.networkState + ", mediaError=" + (audio.error?.code || 0) + ")"
          )), 8000);
        })
      ]);
    } catch (error) {
      audio.pause();
      throw new Error("Ses başlatılamadı: " + error.name + " · " + error.message);
    } finally { clearTimeout(timer); }
  }
}
audio.addEventListener("ended", () => { index = (index + 1) % tracks.length; void load(true).catch(() => {}); });
async function command(action, value, server) {
  if (action === "handoff") {
    handoffId = value.id;
    audio.pause();
    base = server;
    tracks = [{ path: value.path, name: value.name || value.path.split("/").pop(), kind: "muzik" }];
    index = 0;
    if (Number.isFinite(value.volume)) volume = Math.max(0, Math.min(1, value.volume));
    await load(true, value.position);
    void loadGallery(server).then(items => {
      if (base !== server) return;
      const current = tracks[index]?.path;
      const music = items.filter(item => item.kind === "muzik");
      const found = music.findIndex(item => item.path === current);
      if (found >= 0) { tracks = music; index = found; }
    }).catch(() => {});
  } else if (action === "cancel-handoff") {
    if (handoffId === value.id) { audio.pause(); handoffId = null; }
  } else if (action === "refresh") {
    const items = await loadGallery(server);
    const current = base === server ? tracks[index]?.path : undefined;
    tracks = items.filter(item => item.kind === "muzik");
    base = server;
    index = Math.max(0, tracks.findIndex(t => t.path === current));
    if (!current || tracks[index]?.path !== current) {
      audio.pause(); audio.removeAttribute("src"); audio.load();
    }
  } else if (action === "select") {
    if (Number.isInteger(value) && tracks[value]) { index = value; await load(true); }
  } else if (action === "toggle" && tracks.length) {
    if (!audio.getAttribute("src")) await load(true);
    else if (audio.paused) await audio.play();
    else audio.pause();
  } else if ((action === "next" || action === "previous") && tracks.length) {
    index = (index + (action === "next" ? 1 : -1) + tracks.length) % tracks.length;
    await load(true);
  } else if (action === "seek" && audio.readyState >= 1) {
    const duration = state().duration;
    if (duration) audio.currentTime = Math.max(0, Math.min(duration, Number(value) || 0));
  } else if (action === "volume") {
    volume = Math.max(0, Math.min(1, Number(value) || 0)); audio.volume = volume;
  }
  return state();
}
chrome.runtime.onMessage.addListener((message, _sender, reply) => {
  if (message.target !== "audio") return;
  command(message.command, message.value, message.base).then(reply, error => reply({ error: error.message }));
  return true;
});


