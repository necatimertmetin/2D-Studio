import { translateUi as catalogText } from "../../utils/translate";
import { create } from "zustand";
import { outputUrl, jobFileUrl } from "../../api/client";
import { trashMedia, restoreTrashItems, type GallerySource, type MediaSource } from "../../api/endpoints";
import type { GalleryItem } from "../../api/types";
import { showNotification } from "../../state/notifications";
import { refreshGallery, refreshStatus } from "../../state/status";

// isler.js galeriOge: gosterilecek oge (url, kapak, ad) + sunucudaki kayit
export interface VisibleMedia {
  url: string;
  kapak?: string;
  ad: string;
  video: boolean;
  oge?: GalleryItem;
}
export const toVisibleMedia = (c: GalleryItem): VisibleMedia =>
  c.referans_id
    ? { url: `/kutuphane/${c.referans_id}`, kapak: `/kutuphane_kucuk/${c.referans_id}`,
        ad: c.yuklendi || "Referans görsel", video: false, oge: c }
    : c.is_
    ? {
        url: jobFileUrl(c.is_, c.dosya!),
        kapak: `/kapak/is/${c.is_}/${c.dosya}`,
        ad: `zincir_${c.dosya}`,
        video: !!c.video,
        oge: c,
      }
    : {
        url: outputUrl(c.yol!),
        kapak: "/kapak" + outputUrl(c.yol!),
        ad: c.yol!.split("/").pop()!,
        video: !!c.video,
        oge: c,
      };
export const source = (o: GalleryItem): MediaSource =>
  o.is_ ? { is_: o.is_, dosya: o.dosya! } : { yol: o.yol! };
export const getGallerySource = (o: GalleryItem): GallerySource =>
  o.referans_id ? { referans_id: o.referans_id } : source(o);
export const getGalleryItemPath = (o: GalleryItem) =>
  o.referans_id ? `input/zincir/lib/${o.referans_id}.png` : o.is_ ? `zincir_isler/${o.is_}/${o.dosya}` : o.yol!;
export const canConvertToSideBySide = (o: GalleryItem) =>
  !o.yarim && !o.pano && !!o.video && !/_LRF_Full_SBS/.test(o.yol || "");
export const isLocalHost = ["127.0.0.1", "localhost"].includes(location.hostname);

export const GALLERY_FILTERS: [string, string, (o: GalleryItem) => boolean][] = [
  ["hepsi", "Hepsi", () => true],
  ["video", "Videolar", (o) => !!o.video],
  ["gorsel", "Görseller", (o) => !o.video],
  ["fps60", "60+ fps", (o) => !!o.video && typeof o.fps === "number" && o.fps >= 60],
  ["fps60alt", "60 altı fps", (o) => !!o.video && typeof o.fps === "number" && o.fps > 0 && o.fps < 60],
  ["uzun", "5 sn'den uzun", (o) => (o.sure ?? 0) > 5],
  ["sesli", "Sesli", (o) => !!o.video && o.ses === true],
  ["sessiz", "Sessiz", (o) => !!o.video && o.ses === false],
  ["puansiz", "Değerlendirilmemiş", (o) => (o.puan ?? 0) === 0],
  ["iyi", "Beğenilen", (o) => (o.puan ?? 0) > 0],
  ["super", "Süper beğenilenler", (o) => o.puan === 2],
  ["kotu", "Beğenilmeyen", (o) => (o.puan ?? 0) < 0],
];

// goruntuleyici: liste + sira; cop gorunumu ogesiz liste verir (islem dugmeleri cikmaz)
interface Perde {
  liste: VisibleMedia[];
  i: number;
  ac: (liste: VisibleMedia[], i: number) => void;
  kapat: () => void;
}
export const useMediaViewer = create<Perde>((set) => ({
  liste: [],
  i: -1,
  ac: (list, i) => set({ liste: list, i }),
  kapat: () => set({ i: -1 }),
}));

// cop.js copeAt / copGeriAl: onaysiz cope; Ctrl+Z son atilani geri yukler
const geriYigin: string[][] = [];
export async function moveToTrash(items: GalleryItem[], onSuccess?: (o: GalleryItem) => void) {
  const idler: string[] = [];
  for (const o of items) {
    try {
      idler.push((await trashMedia(getGallerySource(o))).cop);
    } catch (e) {
      showNotification((e as Error).message, true);
      continue;
    }
    onSuccess?.(o);
  }
  if (!idler.length) return 0;
  geriYigin.push(idler);
  if (geriYigin.length > 50) geriYigin.shift();
  showNotification(
    catalogText(idler.length === 1 ? "notificationUi.trashed" : "notificationUi.trashedCount", { count: idler.length }),
  );
  refreshGallery();
  refreshStatus();
  return idler.length;
}
export async function restoreFromTrash(idler: string[], hepsi = false) {
  try {
    const r = await restoreTrashItems(idler, hepsi);
    for (let k = geriYigin.length - 1; k >= 0; k--) {
      geriYigin[k] = hepsi
        ? []
        : geriYigin[k].filter((i) => !idler.includes(i));
      if (!geriYigin[k].length) geriYigin.splice(k, 1);
    }
    showNotification(
      r.hatalar.length
        ? `${r.tamam} geri yüklendi; ${r.hatalar.length} yüklenemedi: ${r.hatalar[0]}`
        : `${r.tamam} öğe geri yüklendi.`,
      !!r.hatalar.length,
    );
  } catch (e) {
    showNotification((e as Error).message, true);
  }
  refreshGallery();
  refreshStatus();
  window.dispatchEvent(new Event("studio-audio-library-changed"));
}
export function undoMoveToTrash() {
  const idler = geriYigin.pop();
  if (!idler) return showNotification(catalogText("additional.97a52ae1702d"));
  return restoreFromTrash(idler);
}
export const removeFromTrashBatch = (silinen: string[] | "hepsi") => {
  for (let k = geriYigin.length - 1; k >= 0; k--) {
    geriYigin[k] =
      silinen === "hepsi"
        ? []
        : geriYigin[k].filter((i) => !silinen.includes(i));
    if (!geriYigin[k].length) geriYigin.splice(k, 1);
  }
};
