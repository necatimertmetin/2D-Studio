import { useCallback } from "react";
import {
  getImageDraft,
  updateImageDraft,
  useDraft,
  type Draft,
} from "../../state/draft";
import { create } from "zustand";

// Girdi gorselleri ve videosu (eski arayuzde de bellekte: gorsel, gorsel2, video1; video2 2026-12-10 silindi). Baska bolumler (goruntuleyici, sira) buraya koyabilir.
export type H3ImageSettings = { rol: "referans" | "kare" | "son"; sn?: number };
export type H3ImageInput = H3ImageSettings & { id: string; dosya: File | null };
interface G {
  h3Gorseller: H3ImageInput[];
  devamIs: string | null;
  gorsel: File | null;
  ad?: string;
  gorsel2: File | null;
  ad2?: string;
  video1: File | null;
  koy: (k: 1 | 2, f: File | null, ad?: string) => void;
  videoKoy: (f: File | null) => void;
}

export const useInputs = create<G>((set) => ({
  h3Gorseller: [],
  devamIs: null,
  gorsel: null,
  gorsel2: null,
  video1: null,
  // baska gorsel konunca artik onceki isin devami degil (gorsel.js gorselAyarla)
  koy: (k, f, name) => {
    set(k === 1 ? { gorsel: f, ad: name, devamIs: null } : { gorsel2: f, ad2: name });
  },
  videoKoy: (f) => {
    set({ video1: f });
  },
}));

export function useImageDraft() {
  const hasImage = useInputs((g) => !!g.gorsel);
  const { draft: t, updateDraft: update } = useDraft();
  const change = useCallback(
    (f: (t: Draft) => void) =>
      update((x) => updateImageDraft(x, hasImage, f)),
    [update, hasImage],
  );
  return { t: getImageDraft(t, hasImage), degis: change };
}

// girdi.js kareCiz / kareAl: videonun bir karesi PNG olur
export function drawVideoFrame(v: HTMLVideoElement) {
  const c = document.createElement("canvas");
  c.width = v.videoWidth;
  c.height = v.videoHeight;
  c.getContext("2d")!.drawImage(v, 0, 0);
  return new Promise<File>((ok) =>
    c.toBlob(
      (b) => ok(new File([b!], "kare.png", { type: "image/png" })),
      "image/png",
    ),
  );
}
export function extractVideoFrame(file: File, an: "ilk" | "son") {
  return new Promise<File>((ok, red) => {
    const v = document.createElement("video"),
      url = URL.createObjectURL(file);
    v.muted = true;
    v.playsInline = true;
    v.preload = "auto";
    v.onerror = () => {
      URL.revokeObjectURL(url);
      red(new Error("Video açılamadı."));
    };
    v.onloadeddata = () => {
      v.currentTime = an === "ilk" ? 0.001 : Math.max(0, v.duration - 0.05);
    };
    v.onseeked = async () => {
      const f = await drawVideoFrame(v);
      URL.revokeObjectURL(url);
      ok(f);
    };
    v.src = url;
  });
}
