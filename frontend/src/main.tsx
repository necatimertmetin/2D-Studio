import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import "./utils/i18n";
import "./theme/theater.css";
import { startTwoD, useTwoDStore, openTwoD } from "./pages/twoD/store/useTwoDStore";
import { startStatusPolling } from "./state/status";
if (import.meta.env.PROD) {
  window.addEventListener("vite:preloadError", (event) => {
    // A deployment can remove chunks still referenced by an open tab.
    const key = "zincir-preload-reload";
    if (!navigator.onLine || sessionStorage.getItem(key) === import.meta.url)
      return;
    sessionStorage.setItem(key, import.meta.url);
    event.preventDefault();
    window.location.reload();
  });
}

document.addEventListener("scroll", (event) => {
  const target = event.target === document ? document.scrollingElement : event.target;
  if (!(target instanceof HTMLElement)) return;
  const progress = target.scrollHeight > 0 ? 100 * target.scrollTop / target.scrollHeight : 0;
  target.style.setProperty("--scroll-cord", `${progress}%`);
}, { capture: true, passive: true });

startStatusPolling();
startTwoD();
createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);

const incomingImage = new URLSearchParams(window.location.hash.slice(1)).get("zincir-image");
if (incomingImage && /^[a-f0-9]{40}$/.test(incomingImage) && window.location.pathname === "/2d") {
  openTwoD([...new Set([...useTwoDStore.getState().attachments, incomingImage])]);
  window.history.replaceState(null, "", window.location.pathname + window.location.search);
}

