import { translateUi as localizeReview } from "../../../../utils/translate";
import { translateUi as catalogText } from "../../../../utils/translate";
import { useInputs } from "../../inputs";
import { useState } from "react";
import { api } from "../../../../api/client";
import { submitImageEdit, type KreaLora } from "../../../../api/endpoints";
import { resizeImage } from "../../../../lib/imageData";
import { showNotification } from "../../../../state/notifications";
import { queueStatusMessage, useStudioStatus, refreshStatus } from "../../../../state/status";
import { getImageOutputSettings, useDraft } from "../../../../state/draft";
import {
  REFERENCE_LIMITS,
  getExtraLoras,
  getImageAspectRatio,
  getFramingPhoto,
  NO_LORA,
  getLoraName,
  getReferenceMode,
  getHairMode,
  setPhotoReferences,
  usePhotoReferences,
  type Result,
} from "./model";

// Qwen ile prompt yazma, Krea'ya gonderme, "Direkt üret" ve "Forma koy"
export function useReferenceJobs({
  secLora: selectLora,
  fizikMetni,
  sonuclar,
  fotoLlm,
}: {
  secLora?: KreaLora;
  fizikMetni: string;
  sonuclar: Result[];
  fotoLlm: string;
}) {
  const { draft: t, updateDraft: update } = useDraft();
  const d = useStudioStatus((s) => s.d);
  const photos = usePhotoReferences((s) => s.fotolar);
  const [writing, setWriting] = useState(false),
    [status, setStatus] = useState(""),
    [direkt, setDirekt] = useState(false),
    [uretiyor, setUretiyor] = useState(false);
  const m = getReferenceMode(t),
    birlestir = m === "birlestir",
    enCok = REFERENCE_LIMITS[m];
  const description = ((t.foto_not as string) || "").trim();
  const extra = Object.entries(getExtraLoras(t))
    .filter(([file]) => file !== selectLora?.dosya)
    .map(([file, strength]) => ({ dosya: file, guc: strength }));

  const listSave = (l: Result[]) => {
    setPhotoReferences({ sonuclar: l });
    const dolu = l.filter((s) => s.en);
    update((x) => {
      x.foto_liste = dolu.map((s) => s.en);
      x.foto_boyutlar = dolu.map((s) => s.boyut || null);
    });
  };

  async function promptWrite() {
    const selected = photos.slice(0, enCok);
    if (!selected.length) return showNotification(catalogText("additional.c5448a5c2a7b"), true);
    if (writing) return;
    setWriting(true);
    setStatus(
      d?.cevirici_acik || d?.qwen?.durum === "acik"
        ? ""
        : "Qwen açılıyor, 30–90 sn sürebilir.",
    );
    const ortak = { not: description, fizik: fizikMetni, lora: getLoraName(t), sac: getHairMode(t), foto_llm: fotoLlm };
    try {
      if (birlestir) {
        const images = [];
        for (const f of selected) {
          const k = await resizeImage(f.dosya, selected.length > 1 ? 640 : 1280);
          if (!k) throw new Error("Bir fotoğraf okunamadı.");
          images.push({ gorsel: k, rol: f.rol });
        }
        const r = await api<{ en: string }>("/api/foto_prompt", {
          gorseller: images,
          ...ortak,
        });
        const size = await getImageAspectRatio(getFramingPhoto(selected).dosya);
        update((x) => {
          x.foto_boyut = size;
          x.foto_en = r.en;
        });
      } else {
        let l: Result[] = [];
        for (const [i, f] of selected.entries()) {
          if (selected.length > 1)
            setStatus(`${i + 1}/${selected.length} yazılıyor…`);
          try {
            const k = await resizeImage(f.dosya, 1280);
            if (!k) throw new Error("Fotoğraf okunamadı.");
            const r = await api<{ en: string }>("/api/foto_prompt", {
              gorsel: k,
              ...ortak,
            });
            l = [
              ...l,
              { url: f.url, en: r.en, boyut: await getImageAspectRatio(f.dosya) },
            ];
          } catch (e) {
            l = [
              ...l,
              { url: f.url, en: "", hata: (e as Error).message, boyut: null },
            ];
            if (
              /meşgul|sürüyor|açılıyor|kapanıyor/i.test((e as Error).message)
            ) {
              listSave(l);
              break;
            }
          }
          listSave(l);
        }
      }
    } catch (e) {
      showNotification((e as Error).message, true);
    }
    setStatus("");
    setWriting(false);
  }

  // Krea2, yalniz secili kisi LoRA'si, her is kendi fotografinin oraniyla /api/duzenle (olustur.js duzenleGonder, metin modu)
  async function generation() {
    const jobs = (
      birlestir
        ? [{ en: (t.foto_en as string) || "", boyut: t.foto_boyut as string }]
        : sonuclar
    )
      .map((s) => s.en?.trim())
      .filter((p): p is string => !!p);
    if (!jobs.length) return showNotification(catalogText("additional.d241e545a163"), true);
    const l = selectLora;
    if (!l && getLoraName(t) !== NO_LORA)
      return showNotification(
        catalogText("additional.ta4c2bbe2bced", { v0: (getLoraName(t)) }),
        true,
      );
    // kisi LoRA'si (varsa) + ek LoRA'lar; Metinden'de secili digerleri kalkar
    const selection = [
      ...(l ? [{ dosya: l.dosya, guc: l.varsayilan_guc ?? 1.0 }] : []),
      ...extra,
    ];
    const digerleri = Object.keys(t.g_loralar || {}).filter(
      (x) => !selection.some((s) => s.dosya === x),
    );
    update((x) => {
      x.duzenle_model = "krea";
      x.g_loralar = Object.fromEntries(selection.map((s) => [s.dosya, s.guc]));
    });
    if (digerleri.length)
      showNotification(
        catalogText("additional.t2abf69834341", { v0: (digerleri.length) }),
      );
    setUretiyor(true);
    const ta = useDraft.getState().draft,
      count = ta.duzenle_adet || 1,
      { boyut: size, mp } = getImageOutputSettings(ta, 2);
    try {
      for (const p of jobs) {
        const fd = new FormData();
        fd.append("boyut", size);
        fd.append("prompt", p);
        fd.append("model", "krea");
        fd.append("tr", description);
        fd.append("guc", ta.duzenle_guc || "0.6");
        fd.append("loralar", JSON.stringify(selection));
        fd.append("adet", String(count));
        if (mp !== 2) fd.append("mp", String(mp));
        await submitImageEdit(fd);
      }
      showNotification(
        jobs.length > 1
          ? `${jobs.length} görsel sıraya girdi.`
          : queueStatusMessage(
              d,
              `Görsel çiziliyor${count > 1 ? ` (${count} seed)` : ""}; model ilk açılışta birkaç dakika sürebilir.`,
            ),
      );
    } catch (e) {
      showNotification((e as Error).message, true);
    }
    setUretiyor(false);
    refreshStatus();
  }

  // "Direkt üret": tek is olarak siraya; Qwen sirasi gelince yazar, Krea isleri sunucuda eklenir
  async function direktGenerate() {
    const selected = photos.slice(0, enCok);
    if (!selected.length) return showNotification(catalogText("additional.c5448a5c2a7b"), true);
    setDirekt(true);
    try {
      const { boyut: size, mp } = getImageOutputSettings(useDraft.getState().draft, 2);
      const images = [];
      for (const f of selected) {
        const k = await resizeImage(
          f.dosya,
          birlestir && selected.length > 1 ? 640 : 1280,
        );
        if (!k) throw new Error("Bir fotoğraf okunamadı.");
        images.push({
          gorsel: k,
          rol: f.rol,
          boyut: size,
        });
      }
      const r = await api<{ hemen?: boolean; gpu?: boolean; gorsel: number }>(
        "/api/foto_uret",
        {
          gorseller: images,
          mod: m,
          not: description,
          fizik: fizikMetni,
          lora: getLoraName(t),
          ek_loralar: extra,
          sac: getHairMode(t),
          foto_llm: fotoLlm,
          adet: t.duzenle_adet || 1,
          boyut: size,
          mp,
        },
      );
      showNotification(
        r.hemen
          ? localizeReview("reviewedUi.92bb24a58df2")
          : r.gpu
            ? `Sıraya girdi (${r.gorsel} görsel, Qwen GPU'da). Tekrar basabilirsin.`
            : `İşlemci sırasına girdi (${r.gorsel} görsel): GPU'yu beklemez, boş RAM yeterse hemen başlar. Tekrar basabilirsin.`,
      );
      refreshStatus();
    } catch (e) {
      showNotification((e as Error).message, true);
    }
    setDirekt(false);
  }

  // Promptu Metinden kutusuna koyar; secili kisi LoRA'si ve ek LoRA'lar eklenir (model/adet/oran elle)
  function formaSet() {
    const p = ((t.foto_en as string) || "").trim();
    if (!p) return showNotification(catalogText("additional.d241e545a163"), true);
    const { koy: set } = useInputs.getState();
    set(1, null);
    set(2, null);
    update((x) => {
      x.gmod = "metin";
      x.duzenle = p;
      x.g_loralar = {
        ...(x.g_loralar || {}),
        ...(selectLora ? { [selectLora.dosya]: selectLora.varsayilan_guc ?? 1.0 } : {}),
        ...Object.fromEntries(extra.map((s) => [s.dosya, s.guc])),
      };
    });
    showNotification(
      catalogText("additional.b9920840e599"),
    );
  }

  return {
    promptYaz: promptWrite,
    uret: generation,
    direktUret: direktGenerate,
    formaKoy: formaSet,
    listeKaydet: listSave,
    yaziyor: writing,
    durum: status,
    direkt,
    uretiyor,
  };
}
