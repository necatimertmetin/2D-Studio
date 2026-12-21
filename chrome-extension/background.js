const DEFAULT_ORIGIN = "http://localhost";
async function origin() {
  const { server = DEFAULT_ORIGIN } = await chrome.storage.local.get("server");
  const url = new URL(server);
  if (!["http:", "https:"].includes(url.protocol) || url.username || url.password || url.pathname !== "/" || url.search || url.hash)
    throw new Error("Geçerli bir HTTP veya HTTPS Studio adresi girin.");
  return url.origin;
}

async function sendImage(src) {
  const url = new URL(src);
  if (!["http:", "https:"].includes(url.protocol)) throw new Error("Görsel adresi desteklenmiyor.");
  const response = await fetch(url.href, { credentials: "omit", signal: AbortSignal.timeout(20000) });
  if (!response.ok) throw new Error("Görsel indirilemedi.");
  const blob = await response.blob();
  if (!blob.type.startsWith("image/") || blob.size > 20 * 1024 * 1024) throw new Error("Görsel türü veya boyutu desteklenmiyor.");
  return upload(blob);
}

async function upload(blob) {
  if (!blob.type.startsWith("image/") || blob.size > 20 * 1024 * 1024) throw new Error("Görsel türü veya boyutu desteklenmiyor.");
  const base = await origin();
  const form = new FormData();
  form.append("gorsel", blob, "gorsel." + (blob.type.split("/")[1] || "png"));
  const response = await fetch(base + "/api/kutuphane_yukle", { method: "POST", body: form });
  const data = await response.json();
  if (!response.ok || !/^[a-f0-9]{40}$/.test(data.idler?.[0] || "")) throw new Error(data.hata || "Zincir yüklemesi başarısız.");
  await chrome.tabs.create({ url: base + "/2d#zincir-image=" + data.idler[0] });
}

let creating;
async function audioRequest(message) {
  let timer;
  try {
    return await Promise.race([
      chrome.runtime.sendMessage({ target: "audio", ...message }),
      new Promise((_, reject) => {
        timer = setTimeout(() => reject(new Error("Uzantı oynatıcısı zamanında yanıt vermedi.")), 12000);
      })
    ]);
  } finally { clearTimeout(timer); }
}
async function ensureAudio() {
  const contexts = await chrome.runtime.getContexts({
    contextTypes: ["OFFSCREEN_DOCUMENT"],
    documentUrls: [chrome.runtime.getURL("audio.html")]
  });
  if (contexts.length) return false;
  if (!creating) creating = chrome.offscreen.createDocument({
    url: "audio.html", reasons: ["AUDIO_PLAYBACK"], justification: "Radyo sekmeler kapandığında çalmaya devam eder."
  }).finally(() => { creating = null; });
  await creating;
  return true;
}

async function radio(command, value) {
  const { radioBase } = await chrome.storage.local.get("radioBase");
  const base = radioBase || await origin();
  const created = await ensureAudio();
  if (created && command !== "refresh") {
    const result = await audioRequest({ command: "refresh", base });
    if (result?.error) throw new Error(result.error);
  }
  const result = await audioRequest({ command, value, base });
  if (!result || result.error || !Array.isArray(result.tracks))
    throw new Error(result?.error || "Uzantı oynatıcısı yanıt vermedi.");
  return result;
}

chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.create({ id: "zincir-image", title: "2D’ye götür", contexts: ["image"] });
});
async function isStudioPage(tabId, frameId) {
  try {
    return (await chrome.tabs.sendMessage(tabId, { command: "is-studio" }, { frameId: frameId ?? 0 }))?.isStudio === true;
  } catch { return false; }
}
chrome.contextMenus.onShown?.addListener((info, tab) => {
  if (!tab?.id || !info.contexts.includes("image")) return;
  void isStudioPage(tab.id, info.frameId).then(isStudio => {
    chrome.contextMenus.update("zincir-image", { visible: !isStudio }, () => {
      if (!chrome.runtime.lastError) chrome.contextMenus.refresh();
    });
  });
});
chrome.contextMenus.onClicked.addListener(async (info, tab) => {
  if (info.menuItemId === "zincir-image" && info.srcUrl && tab?.id && !await isStudioPage(tab.id, info.frameId))
    void sendImage(info.srcUrl).catch(async error => {
      const page = chrome.runtime.getURL("popup.html") + "?error=" + encodeURIComponent(error.message);
      await chrome.tabs.create({ url: page });
    });
});

chrome.runtime.onMessage.addListener((message, sender, reply) => {
  if (message.target !== "background") return;
  (async () => {
    if (message.command === "indicator") {
      if (sender.url !== chrome.runtime.getURL("audio.html")) throw new Error("Geçersiz oynatıcı.");
      await chrome.action.setBadgeBackgroundColor({ color: "#c71948" });
      await chrome.action.setBadgeText({ text: message.playing ? "♫" : "" });
      await chrome.action.setTitle({ title: message.playing && message.name ? "2D · " + message.name : "2D" });
      return {};
    }
    if (message.command === "studio-detected") {
      if (sender.frameId !== 0 || !sender.tab?.id) return {};
      const page = new URL(sender.url);
      if (!["http:", "https:"].includes(page.protocol)) return {};
      const { server } = await chrome.storage.local.get("server");
      if (!server) await chrome.storage.local.set({ server: page.origin });
      return {};
    }
    if (message.command === "handoff") {
      const page = new URL(sender.url);
      if (!["http:", "https:"].includes(page.protocol) || typeof message.path !== "string" ||
          !Number.isFinite(message.position) || message.position < 0)
        throw new Error("Radyo bilgisi geçersiz.");
      try { await ensureAudio(); }
      catch (error) { throw new Error("Arka plan oynatıcısı açılamadı: " + error.message); }
      const id = crypto.randomUUID();
      let result;
      try {
        result = await audioRequest({
          command: "handoff", base: page.origin,
          value: { id, path: message.path, name: message.name, position: message.position, volume: message.volume }
        });
      } catch (error) {
        void chrome.runtime.sendMessage({ target: "audio", command: "cancel-handoff", value: { id } }).catch(() => {});
        throw error;
      }
      if (result?.error) throw new Error(result.error);
      if (!result?.playing || !result?.tracks?.length) throw new Error("Uzantı oynatıcısı yanıt vermedi.");
      await chrome.storage.local.set({ radioBase: page.origin, server: page.origin });
      return {};
    }
    if (message.command === "media") {
      const base = await origin();
      const source = new URL(message.src || sender.url);
      const page = new URL(sender.tab?.url || sender.url);
      if (!["http:", "https:"].includes(page.protocol)) throw new Error("Sayfa adresi geçersiz.");
      if (!["http:", "https:"].includes(source.protocol) || /(^|\.)youtube\.com$/.test(page.hostname)) {
        await chrome.tabs.create({ url: base + "/2d#zincir-link=" + encodeURIComponent(page.href) });
        return {};
      }
      const response = await fetch(source.href, { credentials: "omit", signal: AbortSignal.timeout(30000) });
      if (!response.ok) throw new Error("Medya indirilemedi.");
      const blob = await response.blob();
      if (!/^(video|audio)\//.test(blob.type) || blob.size > 20 * 1024 * 1024) throw new Error("Medya türü veya boyutu desteklenmiyor (20 MB).");
      const ext = ({ "video/mp4": "mp4", "audio/mpeg": "mp3", "audio/wav": "wav", "audio/ogg": "ogg", "audio/mp4": "m4a", "audio/flac": "flac", "audio/aac": "aac", "audio/webm": "webm", "audio/opus": "opus" })[blob.type.split(";")[0]];
      if (!ext) throw new Error("Bu medya biçimi sohbet tarafından desteklenmiyor.");
      const bytes = new Uint8Array(await blob.arrayBuffer());
      let binary = "";
      for (let i = 0; i < bytes.length; i += 8192) binary += String.fromCharCode(...bytes.subarray(i, i + 8192));
      const tab = await chrome.tabs.create({ url: base + "/2d" });
      for (let i = 0; i < 40; i++) {
        await new Promise(resolve => setTimeout(resolve, 500));
        try {
          const result = await chrome.tabs.sendMessage(tab.id, { command: "attach-media", data: btoa(binary), name: "medya." + ext, mime: blob.type }, { frameId: 0 });
          if (result?.ok) return {};
        } catch {}
      }
      throw new Error("2D sohbeti medya aktarımına hazır değil.");
    }
    if (message.command === "image") {
      await sendImage(message.src);
      return {};
    }
    if (message.command === "image-data") {
      if (typeof message.data !== "string" || !message.data.startsWith("data:image/png;base64,") || message.data.length > 28000000)
        throw new Error("Görsel geçersiz.");
      await upload(await (await fetch(message.data)).blob());
      return {};
    }
    if (message.command === "radio") return radio(message.action, message.value);
    throw new Error("Bilinmeyen işlem.");
  })().then(result => reply({ ok: true, ...result }), error => reply({ ok: false, error: error.message }));
  return true;
});


