import { translateUi as catalogText } from "../../utils/translate";
import { fetchLoraList } from "../lora/data/loraCache";
import { useCallback, useEffect, useState } from "react";
import { submitImageEdit, type KreaLora } from "../../api/endpoints";
import { extractChips, applyChips, getSelectedLoras } from "../../lib/chip";
import { showNotification } from "../../state/notifications";
import { queueStatusMessage, useStudioStatus, refreshStatus } from "../../state/status";
import { getImageOutputSettings } from "../../state/draft";
import { useInputs, useImageDraft } from "./inputs";
import { getSelectedModel, getModels, isInstructionModel } from "./imageModels";

export function useImageGeneration() {
  const { t, degis: update } = useImageDraft();
  const d = useStudioStatus((s) => s.d);
  const { gorsel: image, ad: name, gorsel2: image2, ad2: name2, koy: set } = useInputs();
  const [list, setList] = useState<KreaLora[]>([]);
  const [timeout, setWait] = useState(false);
  const load = useCallback(async (haber = false) => {
    try {
      const l = await fetchLoraList(haber);
      setList(l);
      if (haber) showNotification(catalogText("additional.tfacc06d97fe3", { v0: (l.length) }));
      return l;
    } catch {
      setList([]);
      return [];
    }
  }, []);
  // eski taslakta metne yazilmis tetik/ifade cipe tasinir (olustur.js gCipAyikla)
  useEffect(() => {
    let active = true;
    load().then((l) => {
      if (!active) return;
      update((x) => {
        const v = extractChips(x, l, x.duzenle || "");
        if (v !== (x.duzenle || "")) x.duzenle = v;
      });
    });
    return () => {
      active = false;
    };
  }, [load, update]);
  // yapistirilan gorsel 1. yuvaya
  useEffect(() => {
    const p = (e: ClipboardEvent) => {
      const f = [...(e.clipboardData?.files ?? [])].find((f) =>
        f.type.startsWith("image/"),
      );
      if (f) set(1, f, "yapıştırılan görsel");
    };
    addEventListener("paste", p);
    return () => removeEventListener("paste", p);
  }, [set]);

  const hasImage = !!image,
    m = getSelectedModel(t, hasImage),
    k2e = hasImage && isInstructionModel(m),
    text = t.duzenle || "";
  const all = getModels(hasImage),
    count = t.duzenle_adet || 1,
    mpShow = !hasImage && m === "krea";
  const ortakCikti = getImageOutputSettings(t, hasImage ? 2 : 6);
  const editRatio =
    t.k2e_boyut === "ortak" ? ortakCikti.boyut : t.k2e_boyut || "kaynak";
  const size =
    hasImage && !k2e ? "kaynak" : k2e ? editRatio : ortakCikti.boyut;
  const { mp } = ortakCikti;

  const send = async (prompt: string, model: string, tr: string) => {
    setWait(true);
    try {
      const fd = new FormData();
      if (hasImage && image)
        fd.append("gorsel", image, image.name || "gorsel.png");
      if (k2e && image2) fd.append("ek", image2, image2.name || "ek.png");
      fd.append("boyut", size === "kaynak" ? ortakCikti.boyut : size);
      if (k2e && size !== "kaynak") fd.append("k2e_boyut", size);
      fd.append("prompt", prompt);
      fd.append("model", model);
      fd.append("tr", tr);
      fd.append("guc", t.duzenle_guc || "0.6");
      const sl = getSelectedLoras(t, list);
      if (sl.length && model !== "zimage")
        fd.append(
          "loralar",
          JSON.stringify(sl.map((l) => ({ dosya: l.dosya, guc: l.guc }))),
        );
      fd.append("adet", String(count));
      if (t.duzenle_seed?.trim()) fd.append("seed", t.duzenle_seed.trim());
      if (mpShow && t.duzenle_adim) fd.append("adim", t.duzenle_adim);
      if (mpShow && t.duzenle_shift) fd.append("shift", t.duzenle_shift);
      if (mpShow && mp !== 6) fd.append("mp", String(mp));
      await submitImageEdit(fd);
      showNotification(
        queueStatusMessage(
          d,
          `Görsel ${hasImage ? "düzenleniyor" : "çiziliyor"}${count > 1 ? ` (${count} seed)` : ""}; model ilk açılışta birkaç dakika sürebilir.`,
        ),
      );
    } catch (e) {
      showNotification((e as Error).message, true);
    }
    setWait(false);
    refreshStatus();
  };
  const start = () => {
    const p = applyChips(t, list, text.trim());
    if (!p) return showNotification("Promptu yaz.", true);
    send(p, m, "");
  };

  return { t, degis: update, gorsel: image, ad: name, gorsel2: image2, ad2: name2, koy: set, liste: list, bekle: timeout, yukle: load, gorselli: hasImage, m, k2e, metin: text, tum: all, adet: count, mpGoster: mpShow, boyut: size, mp, gonder: send, baslat: start };
}

export type ImageGeneration = ReturnType<typeof useImageGeneration>;
