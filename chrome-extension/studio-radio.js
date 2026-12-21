if (window.top === window && document.querySelector('meta[name="2d-studio"]')) {
  let host, busy = false;
  function playingAudio() {
    return [...document.querySelectorAll("audio")].find(audio => {
      if (audio.paused || !audio.currentSrc) return false;
      const url = new URL(audio.currentSrc);
      return url.origin === location.origin && url.pathname.startsWith("/studio-audio/");
    });
  }
  function sync() {
    const audio = playingAudio();
    const dock = [...document.querySelectorAll(".theater-radio")].find(el => el.getBoundingClientRect().width > 0);
    if (!dock) { host?.remove(); host = null; return; }
    if (host?.parentElement === dock) {
      host.style.opacity = audio ? "1" : "0";
      host.style.visibility = audio ? "visible" : "hidden";
      host.style.pointerEvents = audio ? "auto" : "none";
      return;
    }
    if (!audio) return;
    host?.remove();
    host = document.createElement("div");
    host.style.cssText = "position:absolute;top:7px;right:9px;z-index:5;width:24px;height:24px;transition:opacity 180ms ease";
    const shadow = host.attachShadow({ mode: "closed" });
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = "↗";
    button.title = "Uzantıya taşı";
    button.setAttribute("aria-label", "Uzantıya taşı");
    button.style.cssText = "display:grid;place-items:center;width:24px;height:24px;padding:0;box-sizing:border-box;border:1px solid #b18b56;border-radius:50%;background:radial-gradient(circle at 35% 25%,#50212b,#210a12);box-shadow:inset 0 0 0 2px #210a12,inset 0 0 0 3px #795535;color:#e1c18e;font:16px/1 Georgia,serif;cursor:pointer";
    button.addEventListener("mouseenter", () => { button.style.color = "#fff0d4"; });
    button.addEventListener("mouseleave", () => { button.style.color = "#d9b981"; });
    const errorText = document.createElement("div");
    errorText.setAttribute("role", "alert");
    errorText.style.cssText = "display:none;position:absolute;right:0;top:28px;width:190px;padding:6px;background:#210a12;border:1px solid #795535;color:#ff9aa9;font:12px/1.4 system-ui;overflow-wrap:anywhere";
    shadow.append(button, errorText);
    dock.append(host);
    button.addEventListener("click", async event => {
      event.stopPropagation();
      if (busy || !event.isTrusted) return;
      const current = playingAudio();
      const pause = dock.querySelector('button[aria-label="Duraklat"]');
      if (!current || !pause) return;
      const path = new URL(current.currentSrc).pathname.slice("/studio-audio/".length)
        .split("/").map(decodeURIComponent).join("/");
      const position = current.currentTime, volume = current.volume;
      const name = dock.querySelector("[title]")?.getAttribute("title") || path.split("/").pop();
      busy = true;
      errorText.style.display = "none";
      button.textContent = "…";
      try {
        const result = await chrome.runtime.sendMessage({ target: "background", command: "handoff", path, name, position, volume });
        if (!result?.ok) throw new Error(result?.error || "Aktarım başarısız.");
        if (playingAudio() === current) pause.click();
      } catch (error) {
        errorText.textContent = "Aktarım hatası: " + (error.message || String(error));
        errorText.style.display = "block";
      } finally {
        busy = false;
        button.textContent = "↗";
        sync();
      }
    });
  }
  document.addEventListener("playing", sync, true);
  document.addEventListener("pause", sync, true);
  document.addEventListener("ended", sync, true);
  window.addEventListener("resize", sync);
  setInterval(sync, 800);
  sync();
}
