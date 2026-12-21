import { create } from "zustand";

// Both interfaces share the persisted draft schema. Preserve unknown fields.
export const VARSAYILAN = {
  hikaye: "",
  sabit: "",
  parca_sayisi: 3,
  parca_sn: 5,
  renk: 0,
  model: "h3",
  mp: 0.6, // gecerli secenekler /api/h3_ayar'dan (pages/create/video/h3Ayar.ts)
  anahtar_acik: false,
  anahtar_model: "k2e",
  anahtar_onay: true,
  svi: false,
  parcalar: [] as unknown[],
  hazir: null as unknown,
};

export interface PromptChip {
  tur: "tetik" | "hazir";
  dosya: string;
  ad: string;
  metin: string;
  grup?: string;
  yer?: string;
  sira?: number;
  etiket?: string[];
  degis?: unknown;
  tek?: boolean;
}
const duzenlemeAlanlari = [
  "duzenle_model",
  "duzenle_adet",
  "duzenle_seed",
  "g_loralar",
  "g_cipler",
  "duzenle_adim",
  "duzenle_shift",
] as const;

type DuzenlemeAlanlari = Pick<Draft, (typeof duzenlemeAlanlari)[number]>;

export type Draft = typeof VARSAYILAN & {
  tur?: "video" | "gorsel" | "muzik";
  videoPromptBirlesik?: boolean;
  muzik_baslik?: string;
  muzik_tarif?: string;
  muzik_soz?: string;
  muzik_sarkisi?: boolean;
  muzik_model?: string;
  muzik_sure?: string;
  muzik_bpm?: string;
  muzik_ton?: string;
  muzik_dil?: string;
  muzik_seed?: string;
  muzik_referans?: string;
  muzik_referans_ad?: string;
  muzik_olcu?: string;
  muzik_timing_delivery?: string;
  bas?: string;
  vmod?: string;
  gmod?: string;
  oran?: string;
  seed?: number | null;
  duzenle?: string;
  duzenle_model?: string;
  gorsel_duzenleme?: DuzenlemeAlanlari;
  duzenle_guc?: string;
  duzenle_boyut?: string;
  k2e_boyut?: string;
  h3_varsayilan_cikti?: { oran?: string; mp: number };
  duzenle_adet?: number;
  duzenle_diger?: boolean;
  duzenle_mp?: string;
  duzenle_seed?: string;
  duzenle_adim?: string;
  duzenle_shift?: string;
  g_loralar?: Record<string, number>;
  g_cipler?: PromptChip[];
  loralar?: Record<string, number>;
  lora_hepsi?: boolean;
  [k: string]: unknown;
};

const ESKI_ORANLAR: Record<string, string> = { yatay: "16:9", dikey: "9:16", kare: "1:1" };

export function normalizeStoredRatio(value?: string): string | undefined {
  return value?.replace(/^(yatay|dikey|kare)(?=_|$)/, (ratio) => ESKI_ORANLAR[ratio]);
}

function readStoredDraft(): Draft {
  let t: Draft = { ...VARSAYILAN };
  try {
    t = {
      ...VARSAYILAN,
      ...JSON.parse(localStorage.getItem("zincir") || "{}"),
    };
  } catch {
    /* */
  }
  t.oran = normalizeStoredRatio(t.oran);
  t.duzenle_boyut = normalizeStoredRatio(t.duzenle_boyut);
  t.k2e_boyut = normalizeStoredRatio(t.k2e_boyut);
  if (t.h3_varsayilan_cikti)
    t.h3_varsayilan_cikti.oran = normalizeStoredRatio(t.h3_varsayilan_cikti.oran);
  // cekirdek.js ile ayni temizlik
  delete t.netlik;
  delete t.netlikAcildi;
  // 2026-12-07: Wan modelleri silindi, video yalniz H3; eski taslak/profil ne olursa olsun H3 ve H3'e uymayan ayarlar kapali
  Object.assign(t, {
    model: "h3",
    svi: false,
    renk: 0,
    anahtar_acik: false,
    loralar: {},
  });
  if (!["gorsel", "metin", "video"].includes(t.bas as string)) t.bas = "gorsel";
  if (!["son", "ilk"].includes(t.vmod as string)) t.vmod = "son";
  if (t.vmod === "devam") t.vmod = "son";
  if (
    !t.gorsel_duzenleme &&
    ["duzenle", "poz", "lora"].includes(t.gmod ?? "")
  ) {
    t.gorsel_duzenleme = duzenlemeAyarlari(t);
  }
  return t;
}

function duzenlemeAyarlari(t: DuzenlemeAlanlari = {}): DuzenlemeAlanlari {
  return {
    duzenle_model: t.duzenle_model,
    duzenle_adet: t.duzenle_adet,
    duzenle_seed: t.duzenle_seed,
    duzenle_adim: t.duzenle_adim,
    duzenle_shift: t.duzenle_shift,
    g_loralar: t.g_loralar,
    g_cipler: t.g_cipler,
  };
}

export function getImageDraft(t: Draft, hasImage: boolean): Draft {
  return hasImage ? { ...t, ...duzenlemeAyarlari(t.gorsel_duzenleme) } : t;
}

export function updateImageDraft(
  t: Draft,
  hasImage: boolean,
  f: (t: Draft) => void,
) {
  if (!hasImage) {
    f(t);
    return;
  }
  const edit = getImageDraft(t, true);
  f(edit);
  const textAyarlari = duzenlemeAyarlari(t);
  Object.assign(t, edit, textAyarlari, {
    gorsel_duzenleme: duzenlemeAyarlari(edit),
  });
}

export function getImageOutputSettings(t: Draft, defaultMp = 6) {
  const mp = Number(t.duzenle_mp);
  return {
    boyut: t.duzenle_boyut || "16:9",
    mp: mp >= 0.25 && mp <= 16 ? mp : defaultMp,
  };
}

export function resetH3Settings(t: Draft) {
  if (!t.h3_varsayilan_cikti) return;
  Object.assign(t, t.h3_varsayilan_cikti);
  delete t.h3_varsayilan_cikti;
}

interface DraftState {
  draft: Draft;
  updateDraft: (update: (draft: Draft) => void) => void;
}
export const useDraft = create<DraftState>((set) => ({
  draft: readStoredDraft(),
  updateDraft: (update) =>
    set((state) => {
      const draft = structuredClone(state.draft);
      update(draft);
      try {
        localStorage.setItem("zincir", JSON.stringify(draft));
      } catch {
        /* */
      }
      return { draft };
    }),
}));
// Respond to draft changes made in another tab, including the legacy UI.
addEventListener("storage", (event) => {
  if (event.key === "zincir") useDraft.setState({ draft: readStoredDraft() });
});

// Oluştur > Görsel > Düzenle kutusuna prompt yazar (TwoD'nın "Forma koy"u ve hazır şablonlar)
export function putEditPrompt(prompt: string) {
  useDraft.getState().updateDraft((d) => {
    d.tur = "gorsel";
    d.gmod = "duzenle";
    d.duzenle = prompt;
  });
}

// Oluştur > Video'daki senaryo kutusuna yazar ve yazma ekranına döner
export function putVideoStory(story: string) {
  useDraft.getState().updateDraft((d) => {
    d.tur = "video";
    resetH3Settings(d);
    d.hikaye = story;
    d.sabit = "";
    d.notlar = [];
    d.videoPromptBirlesik = true;
    d.parcalar = [];
    d.hazir = null;
  });
}
