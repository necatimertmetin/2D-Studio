// These endpoints keep the backend's existing request and response fields.
import { api } from "./client";
import type { StudioStatus, GalleryItem, JobRecord } from "./types";

// logNo: elimizdeki logun imzasi; ayniysa sunucu logu yollamaz (her 3 sn ~8 KB tasarruf)
export const fetchStatus = (logNo?: string) =>
  api<StudioStatus>(logNo ? `/api/durum?log=${logNo}` : "/api/durum"); // durum.js
export const fetchJobs = () => api<JobRecord[]>("/api/isler"); // durum.js
export const fetchGallery = () => api<GalleryItem[]>("/api/galeri"); // isler.js galeriYukle
export const fetchWatchdogLog = () => api<string[]>("/api/bekci_log"); // durum.js
export const fetchJobDetails = (name: string) =>
  api<{ parcalar?: { en: string }[] }>(
    `/api/detay?is_=${encodeURIComponent(name)}`,
  ); // parca-yeniden.js

// isler.js
export const stopJob = () => api("/api/durdur", {});
export const finishJob = (name: string) => api("/api/bitir", { ad: name });
export const resumeJob = (name: string) => api("/api/devam", { ad: name });
export const retryJob = (id: number) => api("/api/yeniden_dene", { id }); // durum.js uyarilar
// anahtar.js
export const approveKeyframes = (name: string) => api("/api/anahtar_onay", { ad: name });
export const regenerateKeyframe = (name: string, frameNumber: number, end?: string) =>
  api("/api/anahtar_yenile", end == null ? { ad: name, no: frameNumber } : { ad: name, no: frameNumber, bitis: end });
// parca-yeniden.js
export const regenerateFromSegment = (
  name: string,
  segmentNumber: number,
  englishPrompt: string,
  reuseSeed: boolean,
) => api("/api/parcadan_yeniden", { ad: name, no: segmentNumber, en: englishPrompt, seed_ayni: reuseSeed });
// sira: isler.js, sira-secim.js, sira-surukle.js
export const removeQueuedJob = (id: number) => api("/api/sira", { id, islem: "sil" });
export const moveQueuedJob = (id: number, action: "yukari" | "asagi") =>
  api("/api/sira", { id, islem: action });
export const removeQueuedJobs = (ids: number[]) =>
  api<{ adet: number }>("/api/sira", { islem: "toplu_sil", idler: ids });
export const moveQueuedJobs = (ids: number[], target: number) =>
  api("/api/sira", { islem: "toplu_tasi", idler: ids, hedef: target });

// ---- Medya: isler.js galeri, goruntuleyici.js, cop.js ----
export type MediaSource = { is_: string; dosya: string } | { yol: string };
export type GallerySource = MediaSource | { referans_id: string };
export interface TrashItem {
  id: string;
  ad: string;
  video: boolean;
  tur?: string;
  zaman: number;
}
export interface BatchResult {
  tamam: number;
  hatalar: string[];
}
export const rateMedia = (source: GallerySource, rating: number) =>
  api("/api/puan", { ...source, puan: rating });
export const trashMedia = (source: GallerySource) => api<{ cop: string }>("/api/sil", source);
export const fetchTrash = () => api<TrashItem[]>("/api/cop");
export const restoreTrashItems = (ids: string[], all = false) =>
  api<BatchResult>("/api/cop_geri", all ? { hepsi: true } : { idler: ids });
export const deleteTrashItems = (ids: string[], all = false) =>
  api<BatchResult>("/api/cop_sil", all ? { hepsi: true } : { idler: ids });
export const interpolateVideo = (path: string) => api("/api/rife", { yol: path });
export const upscaleMedia = (k: MediaSource) => api("/api/buyut", k);
export const createSideBySideVideo = (k: MediaSource) => api("/api/sbs", k);
export const mergeMedia = (items: MediaSource[]) =>
  api("/api/birlestir", { ogeler: items });
export const showInFolder = (k: GallerySource) => api("/api/klasorde_goster", k);
export const fetchPathDetails = (path: string) =>
  api<Record<string, any>>(`/api/detay?${new URLSearchParams({ yol: path })}`);
export const fetchReferenceDetails = (referenceId: string) =>
  api<{ dosya_yolu: string; bayt: number }>(`/api/detay?${new URLSearchParams({ referans_id: referenceId })}`);
export const uploadVideo = (f: File) => {
  const d = new FormData();
  d.append("video", f);
  return api<{ yol: string }>("/api/video_yukle", d);
};
export const uploadImage = (f: File) => {
  const d = new FormData();
  d.append("gorsel", f, f.name || "gorsel.png");
  return api<{ yol: string }>("/api/gorsel_yukle", d);
};
export interface SavedPrompt {
  model: string;
  metin: string;
}
export const fetchPrompts = () => api<SavedPrompt[]>("/api/promptlar");
export const savePrompt = (model: string, text: string) =>
  api<SavedPrompt[]>("/api/prompt", { model, metin: text });

export const uploadTwoDImages = (files: File[]) => {
  const d = new FormData();
  files.forEach((f) => d.append("gorsel", f, f.name || "gorsel.png"));
  return api<{ idler: string[] }>("/api/kutuphane_yukle", d);
};

// ---- LoRA: ayarlar.js (Wan), olustur.js (Krea) ----
export interface LoraPresetTag {
  ad: string;
  metin: string;
  emoji?: string;
  ara?: string;
  grup?: string;
  gizli?: boolean;
}
export interface LoraCharacter {
  ad: string;
  gorunum: string;
}

export interface KreaLora {
  karakter?: LoraCharacter | null;
  grup: "character" | "clothing" | "style" | "nsfw";
  ad: string;
  dosya: string;
  taban: string | null;
  not: string;
  tetik: string;
  varsayilan_guc: number | null;
  hazirlar?: LoraPresetTag[];
  birlesimler?: unknown[];
}
export const fetchKreaLoras = () => api<KreaLora[]>("/api/gorsel_loralar");
export interface AutomaticKreaLora {
  dosya: string;
  guc: number;
  aktif: boolean;
}
export const fetchAutomaticKreaLoras = () =>
  api<AutomaticKreaLora[]>("/api/krea_otomatik_loralar");
export const saveAutomaticKreaLoras = (list: AutomaticKreaLora[]) =>
  api<AutomaticKreaLora[]>("/api/krea_otomatik_loralar", list);
// Kart gorseli: models/loras'taki <ad>.preview.png ya da o LoRA'yla yapilmis en iyi cikti
export interface LoraCover {
  kapak: string | null;
  kaynak: "dosya" | "cikti" | null;
  sayi: number;
  son: number | null;
}
export const fetchLoraCovers = () =>
  api<Record<string, LoraCover>>("/api/lora_kapaklari");
export const saveLoraNotes = (
  name: string,
  description: string,
  trigger: string,
  character?: LoraCharacter,
) => api("/api/lora_not", { ad: name, not: description, tetik: trigger, karakter: character });
// Gorselsiz LoRA'larin onizlemesini Civitai'den hash ile indirir (ilk sefer hash hesabi dakikalar surebilir)
export const fetchCivitaiPreviews = () =>
  api<{ bulundu: string[]; bulunamadi: string[]; hata: string[] }>(
    "/api/lora_civitai",
    {},
  );
export const openLoraFolder = () => api("/api/lora_klasoru", {});

// ---- Olustur / gorsel: olustur.js duzenleGonder, gceviri ----
export const submitImageEdit = (fd: FormData) => api("/api/duzenle", fd);
export const translateImagePrompts = (prompts: string[]) =>
  api<{ en: string[]; uyari?: string }>("/api/gceviri", { metinler: prompts });

// ---- Olustur / video: yaz.js, ayarlar.js, qwen-oturum.js ----
export type Profile = Record<string, unknown>;
export const startVideoJob = (fd: FormData) => api("/api/baslat", fd);
export const translatePrompt = (body: {
  metin: string;
  tur: string;
  gorsel: string | null;
  gorsel_asil: string | null;
}) => api<{ en: string }>("/api/cevir", body);
export const splitStoryWithQwen = (body: {
  hikaye: string;
  notlar: string[];
  parca_sayisi: number;
  parca_sn: number;
  gorsel: string | null;
  gorsel_asil: string | null;
}) => api<{ sabit: string; parcalar: string[] }>("/api/qwen_bol", body);
export const fetchWorkflowDefaults = () =>
  api<{ sabit?: string }>("/api/workflow_sabit");
export const fetchProfiles = () => api<Record<string, Profile>>("/api/profiller");
export const saveProfile = (name: string, settings: Profile | null) =>
  api<Record<string, Profile>>("/api/profil", { ad: name, ayar: settings });
export const releaseQueuedJob = (id: number) =>
  api("/api/sira", { id, islem: "birak" });
