import { translateUi as catalogText } from "../../../utils/translate";
import type { LoraPresetTag, KreaLora, LoraCover } from "../../../api/endpoints";
import { showNotification } from "../../../state/notifications";

// Krea (/api/gorsel_loralar) + kart gorseli ve kullanim (/api/lora_kapaklari)
export interface RecordEntry {
  ad: string;
  grup: KreaLora["grup"];
  karakter: KreaLora["karakter"];
  not: string;
  tetik: string;
  guc: number | null;
  taban: string | null;
  dosyalar: string[];
  hazirlar: LoraPresetTag[];
  birlesim: number;
  kapak: string | null;
  kapakKaynak: LoraCover["kaynak"];
  sayi: number;
  son: number | null;
}

export const record = (l: KreaLora, k?: LoraCover): RecordEntry => ({
  ad: l.ad,
  grup: l.grup,
  karakter: l.karakter,
  not: l.not,
  tetik: l.tetik,
  guc: l.varsayilan_guc,
  taban: l.taban,
  dosyalar: [l.dosya],
  hazirlar: l.hazirlar || [],
  birlesim: l.birlesimler?.length || 0,
  kapak: k?.kapak ?? null,
  kapakKaynak: k?.kaynak ?? null,
  sayi: k?.sayi ?? 0,
  son: k?.son ?? null,
});

export type LoraSortOrder = "ad" | "son" | "cok";
export const LORA_SORT_COMPARATORS: Record<LoraSortOrder, (a: RecordEntry, b: RecordEntry) => number> = {
  ad: (a, b) => a.ad.localeCompare(b.ad, "tr"),
  son: (a, b) => (b.son ?? 0) - (a.son ?? 0) || a.ad.localeCompare(b.ad, "tr"),
  cok: (a, b) => b.sayi - a.sayi || a.ad.localeCompare(b.ad, "tr"),
};

export type Size = "k" | "o" | "b";
export const CARD_WIDTHS: Record<Size, number> = { k: 140, o: 190, b: 260 };

// Gorselsiz kart icin: "krea2_better_pussy_poses" -> "BP"
export const getInitials = (name: string) =>
  name
    .replace(/^krea2?[_\-. ]*/i, "")
    .split(/[_\-. ]+/)
    .filter((p) => p && !/^v?\d/.test(p))
    .slice(0, 2)
    .map((p) => p[0].toUpperCase())
    .join("") || name.slice(0, 2).toUpperCase();

export const kopyala = (m: string) =>
  navigator.clipboard?.writeText(m).then(
    () => showNotification(catalogText("additional.0bca556b1d6a")),
    () => showNotification(catalogText("additional.b8e72ed65781"), true),
  );
