import { getLocale } from "../utils/translate";
import { acceptTwoDStatus } from "../pages/twoD/store/useTwoDStore";
import type { TwoDStatus } from "../pages/twoD/types";
import { create } from "zustand";
import { fetchWatchdogLog, fetchGallery, fetchJobs } from "../api/endpoints";
import type { StudioStatus, GalleryItem, JobRecord, GenerationTelemetry } from "../api/types";
import { showNotification } from "./notifications";

interface S {
  d: StudioStatus | null;
  an: number;
  baglanti: boolean;
  isler: JobRecord[];
  galeri: GalleryItem[];
  log: string[];
  ihtiyac: { isler: number; log: number };
}
export const useStudioStatus = create<S>(() => ({
  d: null,
  an: 0,
  baglanti: false,
  isler: [],
  galeri: [],
  log: [],
  ihtiyac: { isler: 0, log: 0 },
}));
export const isStudioBusy = (d: StudioStatus | null) =>
  !!d &&
  !!(
    d.calisiyor ||
    d.yan?.calisiyor ||
    d.comfy_mesgul ||
    d.lora_egitim ||
    ["aciliyor", "acik", "kapaniyor"].includes(d.qwen?.durum ?? "")
  );
export const queueStatusMessage = (d: StudioStatus | null, m: string) =>
  isStudioBusy(d) ? "Sıraya eklendi; önündeki işler bitince başlar." : m;

// ComfyUI reports completed sampling steps. Anchor the countdown to the last
// progress event so polling cannot reset the measured step duration.
export function getH3SamplingTimeRemaining(t?: GenerationTelemetry | null, now = Date.now() / 1000): number | null {
  if (!t?.bagli || t.asama !== "h3_sampling" || !/Sampler/i.test(t.sinif ?? "") ||
      !t.adim || t.adim.v < 2 || !t.olay_zamani) return null;
  const { v, max } = t.adim;
  const step = (t.olay_zamani - t.baslangic) / v;
  const age = Math.max(0, now - t.olay_zamani);
  if (step <= 0 || age > step * 1.5) return null;
  return Math.max(0, (max - v) * step - age);
}
export function getRemainingSeconds(
  d: StudioStatus | null,
  an: number,
  kind: "zincir" | "yan",
): number | null {
  if (!d) return null;
  const y = d.yan,
    b = d.bekci,
    gecti = (Date.now() - an) / 1000;
  if (kind === "yan" && y?.tahmin_sn && y.gecen_sn != null)
    return y.tahmin_sn - y.gecen_sn - gecti;
  if (kind === "yan" && y?.tur === "foto") return null;
  if (kind === "zincir" && d.h3_kalan)
    return Math.max(30, d.h3_kalan.tahmin_sn - d.h3_kalan.gecen_sn - gecti);
  if (!b) return null;
  const k = b.toplam
    ? b.toplam.sn
    : b.adim
      ? (b.adim.max - b.adim.v) * b.adim.sn
      : b.asama_kalan;
  if (k == null) return null;
  const bekciGecti = gecti + (b.yas || 0);
  if (kind === "yan" && y?.parca)
    return k + (y.parca[1] - y.parca[0]) * ((b.gecen || 0) + k) - bekciGecti;
  return k - bekciGecti;
}
let titleTimer: number | undefined;
function resetTitle() {
  window.clearTimeout(titleTimer);
  titleTimer = undefined;
  document.title = "2D Studio";
}
function isBitti(
  error: string | null | undefined,
  job?: string,
  queue?: number | null,
) {
  const text = error ? `2D Studio durdu: ${error}` : "İş bitti.";
  if (error)
    try {
      const l = JSON.parse(localStorage.getItem("zincir_uyarilar") || "[]");
      const saat = new Date().toLocaleTimeString(getLocale(), {
        hour: "2-digit",
        minute: "2-digit",
      });
      localStorage.setItem(
        "zincir_uyarilar",
        JSON.stringify(
          [{ saat, metin: text, is_: job, sira: queue ?? null, yeni: true }, ...l].slice(
            0,
            10,
          ),
        ),
      );
    } catch {
      /* storage unavailable */
    }
  resetTitle();
  document.title = error ? "⚠ 2D Studio durdu" : "✓ 2D Studio bitti";
  titleTimer = window.setTimeout(resetTitle, 15000);
  showNotification(text, !!error);
}

type Liste = "isler" | "galeri" | "log";
const dirty = new Set<Liste>(["isler", "galeri", "log"]);
const pending = new Map<Liste, Promise<void>>();
let source: EventSource | null = null;
let lastSequence: number | null = null;
function rememberSequence(eventId: string) {
  if (!eventId) return;
  const next = Number(eventId);
  if (!Number.isSafeInteger(next) || next < 0) return;
  if (lastSequence !== null && next !== lastSequence && next !== lastSequence + 1) {
    // A missed event, a restarted backend, or a replay gap. Refresh source data.
    for (const k of ["isler", "galeri", "log"] as const) dirty.add(k);
  }
  lastSequence = next;
}
function wanted(k: Liste) {
  return k === "galeri" || useStudioStatus.getState().ihtiyac[k] > 0;
}
function refresh(k: Liste): Promise<void> {
  const existing = pending.get(k);
  if (existing) return existing;
  if (!dirty.has(k)) return Promise.resolve();
  dirty.delete(k);
  let failed = false;
  const p = Promise.resolve()
    .then(async () => {
      if (k === "galeri") useStudioStatus.setState({ galeri: await fetchGallery() });
      else if (k === "isler") useStudioStatus.setState({ isler: await fetchJobs() });
      else useStudioStatus.setState({ log: await fetchWatchdogLog() });
    })
    .catch(() => {
      failed = true;
      dirty.add(k);
    })
    .finally(() => {
      pending.delete(k);
      if (!failed && dirty.has(k) && wanted(k) && !document.hidden)
        void refresh(k);
    });
  pending.set(k, p);
  return p;
}
function flush() {
  if (document.hidden || !useStudioStatus.getState().baglanti) return;
  for (const k of dirty) if (wanted(k)) void refresh(k);
}
function invalidate(k: Liste) {
  dirty.add(k);
  flush();
}
function visibility() {
  if (!document.hidden) {
    resetTitle();
    flush();
  }
}
export function startStatusPolling() {
  if (source) return;
  const es = new EventSource("/api/v1/events");
  source = es;
  es.onopen = () => {
    for (const k of ["isler", "galeri", "log"] as const) dirty.add(k);
  };
  es.onerror = () => useStudioStatus.setState({ baglanti: false });
  es.addEventListener("unavailable", () =>
    useStudioStatus.setState({ baglanti: false }),
  );
  es.addEventListener("sync", (e: MessageEvent<string>) => {
    rememberSequence(e.lastEventId);
    // A reconnect may have missed revisions; always reconcile on sync.
    for (const k of ["isler", "galeri", "log"] as const) dirty.add(k);
    window.dispatchEvent(new Event("studio-audio-library-changed"));
    window.dispatchEvent(new Event("studio-tasks-changed"));
    window.dispatchEvent(new Event("studio-specs-changed"));
    flush();
  });
  es.addEventListener("twod", (e: MessageEvent<string>) => {
    rememberSequence(e.lastEventId);
    acceptTwoDStatus(JSON.parse(e.data) as TwoDStatus);
  });
  es.addEventListener("lora", (e: MessageEvent<string>) => {
    rememberSequence(e.lastEventId);
    window.dispatchEvent(new CustomEvent("studio-lora-status", { detail: JSON.parse(e.data) }));
  });
  es.addEventListener("durum", (e: MessageEvent<string>) => {
    rememberSequence(e.lastEventId);
    const d = JSON.parse(e.data) as StudioStatus;
    const prev = useStudioStatus.getState().d;
    useStudioStatus.setState({ d, an: Date.now(), baglanti: true });
    if (prev?.calisiyor && !d.calisiyor) isBitti(d.hata, d.is_?.ad);
    if (prev?.yan?.calisiyor && !d.yan?.calisiyor)
      isBitti(d.yan?.hata, undefined, d.yan?.sira_id ?? prev.yan.sira_id);
    flush();
  });
  es.addEventListener("invalidate", (e: MessageEvent<string>) => {
    rememberSequence(e.lastEventId);
    const { name } = JSON.parse(e.data);
    if (name === "isler" || name === "galeri" || name === "log")
      invalidate(name);
    if (name === "audio") window.dispatchEvent(new Event("studio-audio-library-changed"));
    if (name === "tasks") window.dispatchEvent(new Event("studio-tasks-changed"));
    if (name === "specs") window.dispatchEvent(new Event("studio-specs-changed"));
  });
  document.addEventListener("visibilitychange", visibility);
  window.addEventListener("focus", resetTitle);
}
export function stopStatusPolling() {
  source?.close();
  source = null;
  lastSequence = null;
  document.removeEventListener("visibilitychange", visibility);
  window.removeEventListener("focus", resetTitle);
  resetTitle();
  useStudioStatus.setState({ baglanti: false });
}
// Compatibility: existing callers no longer create a status HTTP request.
export async function refreshStatus() {
  startStatusPolling();
  flush();
}
export async function refreshGallery() {
  dirty.add("galeri");
  await pending.get("galeri");
  await refresh("galeri");
}
export function requestStatusData(k: keyof S["ihtiyac"]) {
  const first = useStudioStatus.getState().ihtiyac[k] === 0;
  useStudioStatus.setState((s) => ({
    ihtiyac: { ...s.ihtiyac, [k]: s.ihtiyac[k] + 1 },
  }));
  if (first) invalidate(k);
  let removed = false;
  return () => {
    if (removed) return;
    removed = true;
    useStudioStatus.setState((s) => ({
      ihtiyac: { ...s.ihtiyac, [k]: Math.max(0, s.ihtiyac[k] - 1) },
    }));
  };
}
