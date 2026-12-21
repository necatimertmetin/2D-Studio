import { localizedRows } from "../../../../utils/translate";
import { translateUi as catalogText } from "../../../../utils/translate";
import { create } from "zustand";
import { ASPECT_RATIOS } from "../../../../lib/constants";
import { showNotification } from "../../../../state/notifications";
import { useDraft, type Draft } from "../../../../state/draft";

// foto-prompt.js (2026-11-19): referans fotograf(lar)dan Qwen (/api/foto_prompt) "Photo of <tetik>." ile baslayan Krea promptu yazar;
// yuz LoRA'dan gelir. "ayri": her foto ayri prompt; "birlestir": rolleriyle tek prompt. "Direkt üret": /api/foto_uret siraya girer.
export const PHOTO_ROLES: [string, string][] = localizedRows([
  ["genel", "additional.mc69b735f9d12"],
  ["poz", "additional.m017273cfea81"],
  ["kiyafet", "additional.m6f605effeaed"],
  ["sac", "additional.m440dac16000b"],
  ["mekan", "additional.md7ee709c68e0"],
  ["isik", "additional.m3f5dd9ead58d"],
]);
const FOTO_VARSAYILAN_ROL = ["genel", "kiyafet", "mekan", "isik"];
export const REFERENCE_LIMITS = { ayri: Infinity, birlestir: 4 };
export const PHOTO_HAIR_OPTIONS: [string, string, string][] = localizedRows([
  ["lora", "additional.m04df23736392", "additional.m059e396446ce"],
  [
    "stil",
    "additional.m4f6500ae06bd",
    "additional.mdf4b52fcc012",
  ],
  ["foto", "additional.mf5e2f55f111a", "additional.m3577e1eb8ba1"],
]);
// "yok": kisi LoRA'si olmadan (2026-12-10); gorunus fotograftan yazilir
export const NO_LORA = "yok";
// Ek LoRA'lar (realizm vb.): {dosya: guc}, kisi LoRA'sinin yanina eklenir
export const getExtraLoras = (t: Draft) =>
  (t.foto_ek as Record<string, number> | undefined) || {};
export const getLoraName = (t: Draft) =>
  (t.foto_lora as string | undefined) || NO_LORA;
export const getReferenceMode = (t: Draft) =>
  t.foto_mod === "birlestir" ? "birlestir" : "ayri";
export const getHairMode = (t: Draft) =>
  PHOTO_HAIR_OPTIONS.some(([k]) => k === t.foto_sac) ? (t.foto_sac as string) : "stil";
export const isVideoFile = (f: File) =>
  f.type.startsWith("video/") ||
  f.type === "image/gif" ||
  /\.(mp4|mov|webm|mkv|avi|m4v|gif)$/i.test(f.name);
export const getFramingPhoto = <T extends { rol: string }>(s: T[]) =>
  s.find((f) => f.rol === "poz") || s[0];
// fotografin en-boy oranina en yakin hazir oran; okunamazsa 3:4
export async function getImageAspectRatio(file: File) {
  try {
    const bmp = await createImageBitmap(file),
      o = bmp.width / bmp.height;
    bmp.close?.();
    return ASPECT_RATIOS.reduce((en, r) =>
      Math.abs(Math.log(r[1] / r[2] / o)) <
      Math.abs(Math.log(en[1] / en[2] / o))
        ? r
        : en,
    )[0];
  } catch {
    return "3:4";
  }
}

export type Photo = { dosya: File; url: string; rol: string };
export type Result = {
  url: string | null;
  en: string;
  hata?: string;
  boyut: string | null;
};
export type Picker = {
  ad: string;
  dosya: File;
  sure: number;
  fps: number;
  url?: string;
  id?: string;
};
// bellekte (eski arayuzdeki gibi): section degisse de kalir, sayfa yenilenince gider (promptlar taslakta kalir)
export const usePhotoReferences = create<{
  fotolar: Photo[];
  sonuclar: Result[] | null;
  sira: File[];
  secici: Picker | null;
}>(() => ({ fotolar: [], sonuclar: null, sira: [], secici: null }));
export const setPhotoReferences = usePhotoReferences.setState;

// listeye bir foto ekler (rolu siradaki varsayilan); sinir doluysa false
export const setInput = (file: File) => {
  const f = usePhotoReferences.getState().fotolar,
    enc = REFERENCE_LIMITS[getReferenceMode(useDraft.getState().draft)];
  if (f.length >= enc) {
    showNotification(catalogText("additional.t7e58c23fc5bb", { v0: (enc) }), true);
    return false;
  }
  setPhotoReferences({
    fotolar: [
      ...f,
      {
        dosya: file,
        url: URL.createObjectURL(file),
        rol: FOTO_VARSAYILAN_ROL[f.length] || "genel",
      },
    ],
  });
  return true;
};

// bellekteki sonuclar; sayfa yenilendiyse taslaktaki promptlardan (gorselsiz) kurulur
export const useReferenceResults = (): Result[] => {
  const t = useDraft((s) => s.draft);
  return (
    usePhotoReferences((s) => s.sonuclar) ??
    ((t.foto_liste as string[] | undefined) || []).map((en, i) => ({
      url: null,
      en,
      boyut: (t.foto_boyutlar as (string | null)[] | undefined)?.[i] || null,
    }))
  );
};
