import { getLocale, translateUi } from "../../../../utils/translate";
import { create } from "zustand";

// LoRA egitimi ortak tipleri, sabitleri ve bellekteki liste (sunucu zincir_lora.py)
export const trainingDescription = () => translateUi("training.description");
export const TRAINING_STEPS = 1000;
export const getTrainingEstimate = (n: number, step: number) => step * 9 + 240 + n * 10;
export const formatClock = (sn: number) =>
  new Date(Date.now() + sn * 1000).toLocaleTimeString(getLocale(), {
    hour: "2-digit",
    minute: "2-digit",
  });
export const formatDuration = (sn?: number | null) =>
  sn == null
    ? ""
    : sn >= 3600
      ? translateUi("time.hoursMinutes", { hours: Math.floor(sn / 3600), minutes: Math.round((sn % 3600) / 60) })
      : translateUi("time.minutes", { minutes: Math.max(1, Math.round(sn / 60)) });
export const normalizeFolderPath = (s: string) =>
  s
    .trim()
    .replace(/^["']+|["']+$/g, "")
    .trim();
const GROUP_COLORS = [
  "var(--legacy-hex-4aa3ff)",
  "var(--legacy-hex-c678dd)",
  "var(--legacy-hex-2ec4b6)",
  "var(--legacy-hex-ff6b9a)",
  "var(--legacy-hex-e5c07b)",
  "var(--legacy-hex-7bd88f)",
  "var(--legacy-hex-9aa5ff)",
  "var(--legacy-hex-56b6c2)",
];
export const getGroupColor = (g: number) =>
  GROUP_COLORS[(g - 1) % GROUP_COLORS.length];

export type Photo = { dosya: string; aciklama?: string };
export type PhotoReview = {
  dosya: string;
  etiketler: string[];
  ele?: boolean;
  grup?: number;
  tut?: string;
  benzerler: string[];
};
export type PhotoIssues = { sorunlar: string[]; not?: string };
export type TrainingProgress = {
  durum?: string;
  ad?: string;
  asama?: string;
  adim?: number;
  toplam?: number;
  gecen_sn?: number;
  kalan_sn?: number;
  kayitlar: string[];
  sonuc?: string;
  hata?: string;
  log: string[];
};
export type PhotoSelection = {
  dosya: string;
  durum: string;
  thumb: string;
  kadraj?: string;
  kalite?: number;
  neden?: string;
};
export type Dictionary<T> = Record<string, Record<string, T>>;

// bellekte: section degisse de kalir (eski arayuzdeki gibi)
export const useTraining = create<{
  fotolar: Photo[];
  yol: string;
  kontrol: Record<string, PhotoReview>;
  yaziyor: boolean;
  dur: boolean;
}>(() => ({ fotolar: [], yol: "", kontrol: {}, yaziyor: false, dur: false }));
export const setTraining = useTraining.setState;

export const getTrainingThumbnailUrl = (path: string, file: string) =>
  `/api/v1/training/datasets/thumbnail?yol=${encodeURIComponent(path)}&dosya=${encodeURIComponent(file)}`;
