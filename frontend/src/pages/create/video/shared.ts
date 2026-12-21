import { translateUi as localizeReview } from "../../../utils/translate";
import { translateUi as catalogText } from "../../../utils/translate";
import { startVideoJob } from "../../../api/endpoints";
import { showNotification } from "../../../state/notifications";
import { queueStatusMessage, useStudioStatus, refreshStatus } from "../../../state/status";
import {
  resetH3Settings,
  useDraft,
  type Draft,
} from "../../../state/draft";
import { extractVideoFrame, useInputs } from "../inputs";

// Qwen/cevirici acilamazken dugme ipucu
export const MESGUL = "ComfyUI'da iş sürüyor, bitince açılır";

// ayarlar.js AYARLAR ve sureler; metinler aynen
export const SETTINGS = {
  parca_sayisi: { min: 1, max: 24, adim: 1, yaz: (v: number) => String(v) },
  parca_sn: { min: 0.5, adim: 0.5, yaz: (v: number) => `${v} sn` },
};
export const getTotalSeconds = (t: Draft) =>
  +(t.parca_sayisi * t.parca_sn).toFixed(1);
// H3: 24 fps, 17k+5 kare (zincir_h3.kare_sayisi)
const h3Kare = (sn: number) =>
  5 + Math.ceil((Math.max(5, Math.round(sn * 24)) - 5) / 17) * 17;
export const getSegmentFrameCount = (t: Draft) => h3Kare(t.parca_sn);
export const notlar = (t: Draft) =>
  Array.from({ length: t.parca_sayisi }, (_, i) =>
    ((t.notlar as string[] | undefined)?.[i] || "").trim(),
  );
type Parca = { en: string; tr?: string; elle?: boolean; bitis?: string };
export const getSegments = (t: Draft) => t.parcalar as Parca[];
export const getPromptText = (t: Draft, k: "sabit" | number) =>
  k === "sabit" ? t.sabit : getSegments(t)[k]?.en || "";
export const saveSharedPrompt = (t: Draft, v: string) => {
  v = (v || "").trim();
  if (!v) return;
  const g = (t.sabitGecmis as string[] | undefined) || [];
  t.sabitGecmis = [v, ...g.filter((x) => x !== v)].slice(0, 12);
};

// 2026-12-07: Wan silindi, video yalniz H3; bitis karesi isteyen modlar H3'te yok, git gecmisinde
export function captureOpeningFrame(
  t: Draft,
  {
    gorsel: image,
    video1,
  }: Pick<ReturnType<typeof useInputs.getState>, "gorsel" | "video1">,
) {
  if (t.bas === "video" && video1) return "video";
  return image ? "gorsel" : "metin";
}

export const VIDEO_MODES: [string, string][] = [
  ["son", "Son karesinden"],
  ["ilk", "İlk karesinden"],
];
export const getVideoMode = (t: Draft) => (t.vmod as string | undefined) || "son";

// yaz.js kaynaklar: secili moda gore baslangic karesi; eksikse hata (bitis karesi modlari H3'te yok, 2026-12-10 silindi)
export async function kaynaklar(t: Draft): Promise<{ ilk?: File }> {
  const input = useInputs.getState();
  const start = captureOpeningFrame(t, input);
  if (start === "video" && input.video1) {
    return {
      ilk: await extractVideoFrame(input.video1, getVideoMode(t) === "ilk" ? "ilk" : "son"),
    };
  }
  return { ilk: input.gorsel ?? undefined };
}

// yaz.js zincirGonder: /api/baslat govdesi birebir
export async function submitVideoPipeline(
  sabit: string,
  segments: { tr: string; en: string }[],
) {
  const t = useDraft.getState().draft;
  if (!segments[0]?.en.trim()) {
    showNotification(catalogText("additional.63c7c26581f1"), true);
    return false;
  }
  try {
    const k = await kaynaklar(t),
      fd = new FormData(),
      { gorsel: image, devamIs: continueIs, h3Gorseller: h3Images } = useInputs.getState();
    const attachments = t.model === "h3" && k.ilk && k.ilk === image
      ? h3Images.flatMap(({ dosya: file, rol, sn }) => file ? [{ dosya: file, rol, sn }] : [])
      : [];
    attachments.forEach(({ dosya: file }, i) => fd.append(`h3_gorsel_${i}`, file));
    if (k.ilk) fd.append("gorsel", k.ilk, k.ilk.name || "gorsel.png");
    fd.append(
      "is",
      JSON.stringify({
        hikaye: t.hikaye,
        sabit,
        parca_sayisi: t.parca_sayisi,
        parca_sn: t.parca_sn,
        renk: t.renk,
        model: t.model,
        mp: t.mp,
        seed: t.seed,
        yerine: t.duzenlenen,
        parcalar: segments,
        loralar: [],
        oran: t.oran || "16:9",
        svi: false,
        devam_is: k.ilk && k.ilk === image ? continueIs : null,
        h3_gorseller: attachments.map(({ rol, sn }) => ({ rol, sn })),
      }),
    );
    await startVideoJob(fd);
    const duzenlendi = !!t.duzenlenen;
    useDraft.getState().updateDraft((x) => {
      if (sabit) saveSharedPrompt(x, sabit);
      x.duzenlenen = null;
      resetH3Settings(x);
    });
    showNotification(
      duzenlendi
        ? localizeReview("reviewedUi.9e8669d61611")
        : queueStatusMessage(useStudioStatus.getState().d, "2D Studio başladı."),
    );
    refreshStatus();
    return true;
  } catch (e) {
    showNotification((e as Error).message, true);
    refreshStatus();
    return false;
  }
}
// Tek prompt formu icin ortak veri modeli. Eski hazir taslaklarin
// uretim metinlerini kaybetmeden yeni forma aktarilmasini saglar.
export function getVideoPrompts(t: Draft): { genel: string; parcalar: string[] } {
  if (t.videoPromptBirlesik === true) {
    return { genel: t.hikaye, parcalar: notlar(t) };
  }
  if (t.hazir) {
    return {
      genel: t.sabit,
      parcalar: Array.from({ length: t.parca_sayisi }, (_, i) =>
        getSegments(t)[i]?.en || "",
      ),
    };
  }
  return {
    genel: [t.sabit.trim(), t.hikaye.trim()].filter(Boolean).join("\n\n"),
    parcalar: notlar(t),
  };
}

export function combineVideoPrompts(t: Draft) {
  if (t.videoPromptBirlesik === true) return;
  const { genel, parcalar: segments } = getVideoPrompts(t);
  t.hikaye = genel;
  t.notlar = segments;
  t.sabit = "";
  t.parcalar = [];
  t.hazir = null;
  t.videoPromptBirlesik = true;
}

export function getVideoProductionPrompts(t: Draft) {
  const { genel, parcalar: segments } = getVideoPrompts(t);
  return segments.map((p) => ({
    tr: "",
    en: [genel.trim(), p.trim()].filter(Boolean).join("\n\n"),
  }));
}

export async function startTextToVideo() {
  const t = useDraft.getState().draft;
  // Yeni form etkinlesene kadar eski formun gonderim davranisini koru.
  if (t.videoPromptBirlesik === true) {
    await submitVideoPipeline("", getVideoProductionPrompts(t));
    return;
  }
  const segments = t.hazir
    ? Array.from({ length: t.parca_sayisi }, (_, i) => {
        const p = getSegments(t)[i];
        return { tr: p?.elle ? "" : p?.tr || "", en: p?.en || "" };
      })
    : notlar(t).map((x) => ({
        tr: "",
        en: [t.hikaye.trim(), x].filter(Boolean).join(" "),
      }));

  await submitVideoPipeline(t.sabit, segments);
}
