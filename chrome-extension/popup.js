const el = id => document.getElementById(id);
let tracks = [], busy = false, seeking = false;
for (let i = 0; i < 58; i++) {
  const bar = document.createElement("i");
  bar.style.height = (5 + 20 * Math.abs(Math.sin(i * 1.7) * Math.cos(i * .38))) + "px";
  el("wave").append(bar);
}
function time(seconds) {
  const n = Math.max(0, Math.floor(seconds || 0));
  return Math.floor(n / 60) + ":" + String(n % 60).padStart(2, "0");
}
function render(state, action) {
  tracks = state.tracks || [];
  const select = el("tracks");
  if (action === "refresh" || select.dataset.ready !== "yes") {
    select.replaceChildren();
    for (const [i, track] of tracks.entries()) select.add(new Option(track.name, String(i)));
    if (!tracks.length) select.add(new Option("Müzik bulunamadı", ""));
    select.dataset.ready = "yes";
  }
  select.value = tracks.length ? String(state.index) : "";
  el("track-name").textContent = tracks[state.index]?.name || "Müzik seçin";
  el("toggle").textContent = state.playing ? "Ⅱ Duraklat" : "▶ Çal";
  document.body.classList.toggle("playing", !!state.playing);
  el("volume").value = state.volume;
  const duration = [state.duration, tracks[state.index]?.seconds]
    .map(Number).find(n => Number.isFinite(n) && n > 0) || 0;
  el("seek").disabled = !duration;
  if (!seeking) {
    el("seek").max = duration || Math.max(1, state.position || 0);
    el("seek").value = Math.min(Number(el("seek").max), state.position || 0);
    el("elapsed").textContent = time(state.position);
  }
  el("duration").textContent = duration ? time(duration) : "—";
  el("connection").textContent = "Bağlı";
  el("connection").className = "connection online";
  el("status").textContent = tracks.length ? "" : "Zincir galerisinde müzik bulunamadı.";
}
async function act(action, value) {
  if (busy) return;
  busy = true;
  try {
    const response = await chrome.runtime.sendMessage({ target: "background", command: "radio", action, value });
    if (!response?.ok || response.error) throw new Error(response?.error || "Zincir’e bağlanılamadı.");
    render(response, action);
  } catch (error) {
    el("connection").textContent = "Bağlantı yok";
    el("connection").className = "connection offline";
    el("status").textContent = error.message + " Zincir’in açık olduğunu kontrol edin.";
  } finally { busy = false; }
}
el("refresh").onclick = () => act("refresh");
for (const action of ["toggle", "next", "previous"]) el(action).onclick = () => act(action);
el("tracks").onchange = () => { if (el("tracks").value !== "") void act("select", Number(el("tracks").value)); };
el("volume").onchange = () => act("volume", Number(el("volume").value));
el("seek").oninput = () => { seeking = true; el("elapsed").textContent = time(Number(el("seek").value)); };
el("seek").onchange = () => { const value = Number(el("seek").value); seeking = false; void act("seek", value); };
chrome.storage.local.get("server").then(({ server }) => { el("server").value = server || "http://localhost"; });
el("settings").onsubmit = async event => {
  event.preventDefault();
  try {
    const url = new URL(el("server").value);
    if (!["http:", "https:"].includes(url.protocol) || url.username || url.password || url.pathname !== "/" || url.search || url.hash)
      throw new Error("Geçerli bir HTTP veya HTTPS Studio adresi girin.");
    await chrome.storage.local.set({ server: url.origin });
    await chrome.storage.local.remove("radioBase");
    await act("refresh");
  } catch (error) { el("status").textContent = error.message; }
};
const error = new URLSearchParams(location.search).get("error");
if (error) el("status").textContent = error;
else void act("refresh");
setInterval(() => { if (!seeking && !error) void act("status"); }, 1000);
