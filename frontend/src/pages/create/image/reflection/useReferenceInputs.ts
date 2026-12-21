import { translateUi as catalogText } from "../../../../utils/translate";
import { useCallback, useEffect, useState } from "react";
import { showNotification } from "../../../../state/notifications";
import { useDraft } from "../../../../state/draft";
import { formatVideoTime, uploadVideo, captureLocalFrame, loadLocalVideo } from "../videoTools";
import { REFERENCE_LIMITS, setInput, getReferenceMode, setPhotoReferences, usePhotoReferences, isVideoFile } from "./model";

// Foto girisi: dosya/surukle, link indirme, sayfaya yapistirma, videodan kare
export function useReferenceInputs() {
  const [indiriyor, setIndiriyor] = useState(false),
    [selectYazi, setSelectYazi] = useState(""),
    [link, setLink] = useState("");

  // video kare secici: yerelde oynar; oynatamazsa (ya da GIF) sunucuya yuklenir (/api/video_elif/yukle)
  const videoOpen = useCallback(async (f?: File, sunucuda = false) => {
    const s = usePhotoReferences.getState();
    if (s.secici?.url) URL.revokeObjectURL(s.secici.url);
    if (!f) {
      const [ilk, ...remaining] = s.sira;
      f = ilk;
      setPhotoReferences({ sira: remaining });
    }
    setPhotoReferences({ secici: null });
    if (!f) return;
    const name = f.name.replace(/\.\w+$/, "");
    const url =
      sunucuda || /gif$/i.test(f.type) || /\.gif$/i.test(f.name)
        ? null
        : URL.createObjectURL(f);
    setSelectYazi(`${f.name}: açılıyor…`);
    const yerel = url && (await loadLocalVideo(url));
    if (yerel)
      setPhotoReferences({ secici: { ad: name, dosya: f, url, sure: yerel.sure, fps: 30 } });
    else {
      if (url) URL.revokeObjectURL(url);
      try {
        const r = await uploadVideo(f, (o) =>
          setSelectYazi(
            `${f!.name}: ${o < 1 ? `yükleniyor %${Math.round(o * 100)}` : "açılıyor…"}`,
          ),
        );
        setPhotoReferences({ secici: { ad: name, dosya: f, ...r } });
      } catch (e) {
        showNotification(`${f.name}: ${(e as Error).message}`, true);
        setSelectYazi("");
        return videoOpen();
      }
    }
    setSelectYazi("");
  }, []);

  const add = useCallback(
    (files: File[]) => {
      const uygun = files.filter(
        (f) => f.type.startsWith("image/") || isVideoFile(f),
      );
      if (files.length && !uygun.length)
        return showNotification(catalogText("additional.a513fedfb0b6"), true);
      const videolar = uygun.filter(isVideoFile),
        images = uygun.filter((f) => !isVideoFile(f));
      const enc = REFERENCE_LIMITS[getReferenceMode(useDraft.getState().draft)],
        yer = enc - usePhotoReferences.getState().fotolar.length;
      if (images.length > yer)
        showNotification(
          catalogText("additional.t1f599dca5e63", { v0: (enc), v1: (images.length - yer) }),
          true,
        );
      images.slice(0, Math.max(0, yer)).forEach(setInput);
      setPhotoReferences((s) => ({ sira: [...s.sira, ...videolar] }));
      if (!usePhotoReferences.getState().secici && videolar.length) videoOpen();
    },
    [videoOpen],
  );

  // linkten: sunucu indirir (/api/v1/images/share-link)
  const linkAdd = useCallback(
    async (url: string) => {
      url = (url || "").trim();
      if (!url || indiriyor) return;
      if (!/^https?:\/\//i.test(url))
        return showNotification(catalogText("additional.6c2103073457"), true);
      setIndiriyor(true);
      try {
        const r = await fetch(`/api/v1/images/share-link?url=${encodeURIComponent(url)}`);
        if (!r.ok)
          throw new Error(
            (await r.json().catch(() => ({}))).hata ||
              `Link indirilemedi (${r.status})`,
          );
        const blob = await r.blob();
        add([
          new File([blob], r.headers.get("X-Dosya") || "link", {
            type: blob.type,
          }),
        ]);
        setLink("");
      } catch (e) {
        showNotification((e as Error).message, true);
      }
      setIndiriyor(false);
    },
    [add, indiriyor],
  );

  // sayfaya yapistirma: gorsel/video dosyasi ya da (kutu disinda) link
  useEffect(() => {
    const p = (e: ClipboardEvent) => {
      const ds = [...(e.clipboardData?.files ?? [])].filter(
        (f) => f.type.startsWith("image/") || isVideoFile(f),
      );
      if (ds.length) {
        e.preventDefault();
        add(ds);
        return;
      }
      const yazi = (e.target as HTMLElement)?.closest?.(
          "input, textarea, [contenteditable]",
        ),
        text = e.clipboardData?.getData("text").trim() || "";
      if (!yazi && /^https?:\/\/\S+$/i.test(text)) {
        e.preventDefault();
        linkAdd(text);
      }
    };
    addEventListener("paste", p);
    return () => removeEventListener("paste", p);
  }, [add, linkAdd]);

  async function frameAdd(v: HTMLVideoElement) {
    const s = usePhotoReferences.getState().secici;
    if (!s) return;
    v.pause();
    const an = v.currentTime;
    try {
      let blob: Blob | null;
      if (s.url) {
        blob = await captureLocalFrame(v);
        if (!blob)
          throw new Error(
            "Kare alınamadı; 'Görüntü gelmiyorsa sunucuda aç'ı dene.",
          );
      } else {
        const r = await fetch(
          `/api/v1/videos/reference/frame?id=${s.id}&t=${an.toFixed(3)}&tur=ham`,
        );
        if (!r.ok)
          throw new Error(
            (await r.json().catch(() => ({}))).hata ||
              `Kare alınamadı (${r.status})`,
          );
        blob = await r.blob();
      }
      if (
        setInput(
          new File([blob], `${s.ad || "video"}_${an.toFixed(2)}sn.jpg`, {
            type: "image/jpeg",
          }),
        )
      )
        showNotification(catalogText("additional.t2fee376cf00f", { v0: (formatVideoTime(an)) }));
    } catch (e) {
      showNotification((e as Error).message, true);
    }
  }

  return {
    ekle: add,
    linkEkle: linkAdd,
    videoAc: videoOpen,
    kareEkle: frameAdd,
    indiriyor,
    secYazi: selectYazi,
    link,
    setLink,
  };
}
