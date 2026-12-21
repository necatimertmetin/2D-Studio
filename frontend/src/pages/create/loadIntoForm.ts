import { translateUi as localizeReview } from "../../utils/translate";
import { translateUi as catalogText } from "../../utils/translate";
import { translateUi } from "../../utils/translate";
import { api, jobFileUrl } from "../../api/client";
import { showNotification, confirmAction } from "../../state/notifications";
import { refreshStatus } from "../../state/status";
import { updateImageDraft, useDraft, VARSAYILAN } from "../../state/draft";
import { useInputs, type H3ImageSettings } from "./inputs";
import { navigateToSection } from "../../router/navigate";
import { EDIT_MODELS } from "./imageModels";

type MediaDetails = {
  h3_gorseller?: H3ImageSettings[];
  bitis_var?: boolean;
  hikaye?: string;
  sabit?: string;
  parcalar: { en: string; tr?: string; bitis?: string }[];
  sureler: number[];
  renk: number;
  model?: string;
  mp?: number;
  seed?: number | null;
  svi?: boolean;
  oran?: string;
  devam_is?: string | null;
  loralar?: { ad: string; guc: number }[];
  anahtar?: { model: string; onay?: boolean };
};

async function isiFormaAl(name: string, queueId?: number) {
  const d = await api<MediaDetails>(`/api/detay?is_=${encodeURIComponent(name)}`);
  if (queueId == null && !d.parcalar?.[0]?.en?.trim())
    throw new Error("Bu işin kayıtlı video promptu bulunamadı.");
  const r = await fetch(jobFileUrl(name, "baslangic.png"));
  if (!r.ok && r.status !== 404)
    throw new Error("Başlangıç karesi yüklenemedi.");
  const h3Images = await Promise.all((d.h3_gorseller ?? []).map(async (settings, i) => {
    const nameFile = `h3_gorsel_${i}.png`;
    const result = await fetch(jobFileUrl(name, nameFile));
    if (!result.ok) throw new Error("Ek video görseli yüklenemedi.");
    return { ...settings, id: `kayit-${i}`, dosya: new File([await result.blob()], nameFile, { type: "image/png" }) };
  }));
  if (d.bitis_var) {
    const last = await fetch(jobFileUrl(name, "bitis.png"));
    if (!last.ok) throw new Error("Bitiş karesi yüklenemedi.");
    h3Images.push({ rol: "son", id: "bitis", dosya: new File([await last.blob()], "bitis.png", { type: "image/png" }) });
  }
  useInputs.setState({ h3Gorseller: h3Images });
  const next = queueId != null;
  const promptlar = d.parcalar.map((p) => p.en?.trim() || p.tr?.trim() || "");
  const hikaye = d.sabit?.trim() || "";
  const g = useInputs.getState();
  if (r.ok) {
    g.koy(
      1,
      new File([await r.blob()], "baslangic.png", { type: "image/png" }),
      "işin başlangıç görseli",
    );
    if (next) useInputs.setState({ devamIs: d.devam_is || null });
  } else g.koy(1, null);
  useDraft.getState().updateDraft((x) => {
    x.h3_varsayilan_cikti ??= { oran: x.oran, mp: x.mp };
    Object.assign(x, {
      hikaye,
      sabit: "",
      videoPromptBirlesik: true,
      sabitElle: false,
      parca_sayisi: d.parcalar.length,
      parca_sn: d.sureler[0] ?? VARSAYILAN.parca_sn,
      // 2026-12-07: video yalniz H3; eski Wan isi de H3 olarak gelir (LoRA, SVI, renk, anahtar kare yok)
      model: "h3",
      mp: d.mp ?? x.h3_varsayilan_cikti.mp,
      seed: d.seed ?? null,
      oran: d.oran || "16:9",
      duzenlenen: queueId ?? null,
      parcalar: [],
      notlar: promptlar,
      hazir: null,
      tur: "video",
      bas: r.ok ? "gorsel" : "metin",
    });
  });
  navigateToSection("olustur");
  scrollTo(0, 0);
}

const taslakDolu = () => {
  const t = useDraft.getState().draft;
  return !!(
    t.hikaye.trim() ||
    t.hazir ||
    (t.notlar as string[] | undefined)?.some((n) => n?.trim())
  );
};

// goruntuleyici.js ps-forma: bitmis isi Yeni'de bastan duzenle
export async function loadJobIntoForm(name: string) {
  if (
    taslakDolu() &&
    !(await confirmAction(
      catalogText("additional.929015fadfbd"),
      "Forma al",
    ))
  )
    return false;
  try {
    await isiFormaAl(name);
    showNotification(catalogText("additional.bc1b3fb02858"));
    return true;
  } catch (e) {
    showNotification((e as Error).message, true);
    return false;
  }
}

const b64Dosya = (b64: string | undefined, name: string) =>
  b64
    ? new File([Uint8Array.from(atob(b64), (c) => c.charCodeAt(0))], name, {
        type: "image/png",
      })
    : null;
type GIs = {
  png?: string;
  ek?: string;
  model?: string;
  boyut?: string;
  guc?: number;
  prompt?: string;
  mp?: number;
  loralar?: { dosya: string; guc: number }[];
};

type GorselCikti = Omit<GIs, "png" | "ek" | "loralar"> & {
  tur?: string;
  en?: string;
  mp?: number;
  adim?: number;
  shift?: number;
  seed_metin?: string;
  seed?: number;
  bolgesel?: unknown;
  yuklendi?: string;
  girdi_var?: boolean;
  ek_var?: boolean;
  girdiler?: string[];
  loralar?: { dosya: string; guc: number; oto?: boolean }[];
};

export async function loadImageIntoForm(path: string) {
  try {
    const d = await api<GorselCikti>(`/api/detay?yol=${encodeURIComponent(path)}`);
    const { model, en } = d;
    if (d.tur !== "duzenle" || d.bolgesel || d.yuklendi || typeof en !== "string")
      throw new Error("Bu görselin kayıtlı üretim ayarları bulunamadı.");
    if (!model || !EDIT_MODELS.some(([id]) => id === model))
      throw new Error("Bu görselin modeli artık Görsel formunda yok.");

    const names = d.girdiler ?? [];
    const main = names.find((name) => !/_ek2?\.png$/.test(name));
    const extra = names.find((name) => name.endsWith("_ek.png"));
    if ((!main && (d.girdi_var || d.guc != null || model.startsWith("k2e") || extra)) ||
        (!extra && d.ek_var))
      throw new Error("Bu çıktının kaynak görsellerinden biri diskte bulunamadı.");

    const t = useDraft.getState().draft;
    const g = useInputs.getState();
    if ((t.duzenle?.trim() || t.g_cipler?.length || g.gorsel || g.gorsel2) &&
        !(await confirmAction(catalogText("additional.4d7f2573dc39"), translateUi("ui.editInCreate"))))
      return false;

    const inputAl = async (name?: string) => {
      if (!name) return null;
      const r = await fetch(`/girdi/${encodeURIComponent(name)}`, {
        signal: AbortSignal.timeout?.(30000),
      });
      if (!r.ok) throw new Error("Kaynak görsel yüklenemedi.");
      const blob = await r.blob();
      return new File([blob], name, { type: blob.type || "image/png" });
    };
    const [ilk, ikinci] = await Promise.all([inputAl(main), inputAl(extra)]);
    g.koy(1, ilk, main);
    g.koy(2, ikinci, extra);
    useDraft.getState().updateDraft((draft) => updateImageDraft(draft, !!ilk, (x) => {
      x.tur = "gorsel";
      x.gmod = ilk ? "duzenle" : "metin";
      x.duzenle_model = model;
      if (ilk) x.k2e_boyut = d.boyut && d.boyut !== "kaynak" ? "ortak" : "kaynak";
      if (!ilk || (d.boyut && d.boyut !== "kaynak")) {
        x.duzenle_boyut = d.boyut || "16:9";
      }
      x.duzenle_mp = String(d.mp ?? 6);
      x.duzenle_guc = String(d.guc ?? 0.6);
      x.duzenle_seed = d.seed_metin ?? (Number.isSafeInteger(d.seed) ? String(d.seed) : "");
      x.duzenle_adim = d.adim == null ? "" : String(d.adim);
      x.duzenle_shift = d.shift == null ? "" : String(d.shift);
      x.duzenle_adet = 1;
      x.g_loralar = Object.fromEntries(
        (d.loralar ?? []).filter((l) => !l.oto).map((l) => [l.dosya, l.guc]),
      );
      x.duzenle = en;
      x.g_cipler = [];
    }));
    navigateToSection("olustur");
    showNotification(catalogText("additional.f17c81a4379e"));
    return true;
  } catch (e) {
    showNotification((e as Error).message, true);
    return false;
  }
}

// isler.js data-duzenle: zincir isi duzenlenirken sirada bekler; gorsel isi sira-yeni.js siraYeniyeAl ile siradan cikip Yeni'ye gelir
export async function editQueuedJob(x: {
  id: number;
  is_?: string | null;
  gorsel_is?: unknown;
}) {
  if (x.gorsel_is) {
    if (
      !(await confirmAction(
        localizeReview("reviewedUi.78351cd99ae7"),
        "Yeni'ye al",
      ))
    )
      return;
    let g: GIs;
    try {
      g = (
        await api<{ gorsel: GIs }>("/api/sira", {
          id: x.id,
          islem: "yeniye_al",
        })
      ).gorsel;
    } catch (e) {
      return showNotification((e as Error).message, true);
    }
    useDraft.getState().updateDraft((draft) => updateImageDraft(draft, !!g.png, (t) => {
      t.tur = "gorsel";
      t.gmod = g.png ? "duzenle" : "metin";
      if (g.model) t.duzenle_model = g.model;
      if (g.png) t.k2e_boyut = g.boyut && g.boyut !== "kaynak" ? "ortak" : "kaynak";
      if (!g.png || (g.boyut && g.boyut !== "kaynak")) {
        t.duzenle_boyut = g.boyut || "16:9";
      }
      t.duzenle_mp = String(g.mp ?? 6);
      if (g.guc != null) t.duzenle_guc = String(g.guc);
      t.duzenle_adet = 1;
      t.duzenle_seed = "";
      t.duzenle_adim = "";
      t.duzenle_shift = "";
      t.g_loralar = Object.fromEntries(
        (g.loralar || []).map((l) => [l.dosya, l.guc]),
      );
      t.duzenle = g.prompt || "";
      t.g_cipler = []; // GorselForm acilinca tam prompttaki tetik/ifade cipe ayrilir
    }));
    const gi = useInputs.getState();
    gi.koy(
      1,
      b64Dosya(g.png, "siradan.png"),
      g.png ? "sıradan gelen görsel" : undefined,
    );
    gi.koy(2, b64Dosya(g.ek, "siradan_ek.png"), "sıradan gelen ek görsel");
    navigateToSection("olustur");
    showNotification(
      catalogText("additional.053b3b162996"),
    );
    refreshStatus();
    return;
  }
  const t = useDraft.getState().draft;
  if (
    taslakDolu() &&
    t.duzenlenen !== x.id &&
    !(await confirmAction(
      catalogText("additional.929015fadfbd"),
      translateUi("ui.edit"),
    ))
  )
    return;
  try {
    await api("/api/sira", { id: x.id, islem: "duzenle" });
    await isiFormaAl(x.is_!, x.id);
    showNotification(catalogText("additional.a633c3b85c6d"));
  } catch (e) {
    showNotification((e as Error).message, true);
  }
  refreshStatus();
}
