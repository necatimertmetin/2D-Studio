const isStudio = !!document.querySelector('meta[name="2d-studio"]');
chrome.runtime.onMessage.addListener((message, _sender, reply) => {
  if (message.command === "is-studio") reply({ isStudio });
  if (message.command === "attach-media" && isStudio && document.querySelector(".cl-composer[data-media-ready]")) {
    window.postMessage({ type: "2d-extension-media", data: message.data, name: message.name, mime: message.mime }, location.origin);
    reply({ ok: true });
  }
});

if (isStudio && window.top === window) {
  void chrome.runtime.sendMessage({ target: "background", command: "studio-detected" }).catch(() => {});
}

if (!isStudio) {
const button = document.createElement("button");
button.type = "button";
button.style.cssText = "all:initial;position:fixed;z-index:2147483647;display:none;align-items:center;gap:0;background:linear-gradient(135deg,#531422,#291017);color:#f5f0e6;border:1px solid #b6956e;border-radius:20px;padding:2px;font:600 11px system-ui;cursor:pointer;box-shadow:0 2px 8px #0006;opacity:.65;transition:opacity 150ms;overflow:hidden;transform:translateX(-100%)";
const avatar = document.createElement("img");
avatar.src = chrome.runtime.getURL("2d-avatar.webp");
avatar.alt = "";
avatar.style.cssText = "all:initial;display:block;width:32px;height:32px;flex-shrink:0;object-fit:cover;object-position:center;border-radius:50%;border:1px solid #b6956e;pointer-events:none";
const label = document.createElement("span");
label.textContent = "2D’ye götür";
label.style.cssText = "pointer-events:none;max-width:0;opacity:0;overflow:hidden;white-space:nowrap;transition:max-width 180ms,opacity 150ms,padding 180ms";
button.setAttribute("aria-label", "2D’ye götür");
button.title = "2D’ye götür";
button.append(avatar, label);
document.documentElement.append(button);
let image, timer;
button.addEventListener("pointerenter", () => { button.style.opacity = "1"; label.style.maxWidth = "180px"; label.style.opacity = "1"; label.style.padding = "0 8px 0 6px"; });
button.addEventListener("pointerleave", () => { button.style.opacity = ".65"; label.style.maxWidth = "0"; label.style.opacity = "0"; label.style.padding = "0"; });
function hide() { clearTimeout(timer); button.style.display = "none"; image = null; }
function position() {
  if (!image?.isConnected) return hide();
  const r = image.getBoundingClientRect();
  if (r.right <= 0 || r.left >= innerWidth || r.bottom <= 0 || r.top >= innerHeight) return hide();
  button.style.left = Math.max(38, Math.min(innerWidth - 2, r.right - 12)) + "px";
  button.style.top = Math.max(0, r.top + 12) + "px";
}
function imageAt(x, y) {
  for (const element of document.elementsFromPoint(x, y)) {
    if (!(element instanceof HTMLImageElement || element instanceof HTMLVideoElement || element instanceof HTMLAudioElement)) continue;
    const r = element.getBoundingClientRect();
    if (r.width >= 100 && (element instanceof HTMLAudioElement ? r.height >= 20 : r.height >= 100) && (!(element instanceof HTMLImageElement) || element.naturalWidth > 0)) return element;
  }
  return null;
}
document.addEventListener("pointermove", event => {
  if (button.contains(event.target)) return;
  const selected = imageAt(event.clientX, event.clientY);
  if (selected === image) return;
  hide();
  if (!selected) return;
  image = selected;
  label.textContent = selected instanceof HTMLVideoElement ? "Videoyu 2D’ye götür" : selected instanceof HTMLAudioElement ? "Sesi 2D’ye götür" : "2D’ye götür";
  timer = setTimeout(() => {
    if (!image) return;
    button.style.display = "inline-flex";
    position();
  }, 450);
}, { capture: true, passive: true });
window.addEventListener("scroll", position, true);
window.addEventListener("resize", position);
document.addEventListener("pointerleave", hide);
button.addEventListener("click", async event => {
  event.preventDefault(); event.stopPropagation();
  const selected = image;
  if (!selected) return;
  label.textContent = "Gönderiliyor…";
  try {
    if (selected instanceof HTMLMediaElement) {
      const result = await chrome.runtime.sendMessage({ target: "background", command: "media", src: selected.currentSrc || selected.src });
      if (!result?.ok) throw new Error(result?.error || "Medya gönderilemedi.");
      label.textContent = "Gönderildi";
      return;
    }
    let result = await chrome.runtime.sendMessage({ target: "background", command: "image", src: selected.currentSrc || selected.src });
    if (!result?.ok) {
      if (!selected.naturalWidth || selected.naturalWidth * selected.naturalHeight > 16000000) throw new Error(result?.error || "Görsel okunamadı.");
      const canvas = document.createElement("canvas");
      canvas.width = selected.naturalWidth; canvas.height = selected.naturalHeight;
      canvas.getContext("2d").drawImage(selected, 0, 0);
      const data = canvas.toDataURL("image/png");
      if (data.length > 28000000) throw new Error("Görsel çok büyük.");
      result = await chrome.runtime.sendMessage({ target: "background", command: "image-data", data });
    }
    if (!result?.ok) throw new Error(result?.error || "Bağlantı kurulamadı.");
    label.textContent = "Gönderildi";
  } catch (error) {
    label.textContent = "Hata";
    alert("Zincir: " + error.message);
  }
  setTimeout(() => { label.textContent = "2D’ye götür"; }, 1500);
});
}

