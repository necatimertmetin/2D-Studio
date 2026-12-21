import { useState } from "react";
import { api } from "../../../../api/client";
import { showNotification } from "../../../../state/notifications";
import { setTraining, useTraining, type Photo } from "./model";

type QDurum = { qwen?: { durum?: string; hata?: string } };

// Qwen GPU oturumunu acar ve bekler; zaten aciksa false (kapatmayi baskasina birakir)
async function gpuAc(statusWrite: (m: string) => void) {
  let q = (await api<QDurum>("/api/durum")).qwen || {};
  if (q.durum === "acik") return false;
  const biz = !q.durum;
  if (biz) await api("/api/qwen_oturum", { islem: "ac" });
  for (;;) {
    if (useTraining.getState().dur) {
      if (biz)
        await api("/api/qwen_oturum", { islem: "bitir" }).catch(() => {});
      throw new Error("Durduruldu.");
    }
    q = (await api<QDurum>("/api/durum")).qwen || {};
    if (q.durum === "acik") return biz;
    if (!q.durum) throw new Error(q.hata || "Qwen GPU oturumu açılamadı.");
    statusWrite(
      q.durum === "sirada"
        ? "Qwen GPU sırasında; önündeki iş bitince açılır..."
        : "Qwen GPU'da açılıyor (ComfyUI kapanıyor), ~1 dk...",
    );
    await new Promise((r) => setTimeout(r, 2000));
  }
}

// ortak Qwen dongusu: GPU secildiyse oturumu acar, fotolari sirayla isler, durdurulabilir
export function useQwenMode(gpu: boolean) {
  const [qStatus, setQStatus] = useState("");
  async function kind(
    queue: Photo[],
    fiil: string,
    bitti: string,
    isle: (f: Photo, gpu: boolean) => Promise<void>,
  ) {
    if (useTraining.getState().yaziyor) return;
    setTraining({ yaziyor: true, dur: false });
    let bizActik = false;
    try {
      if (gpu) bizActik = await gpuAc(setQStatus);
      for (const [i, f] of queue.entries()) {
        if (useTraining.getState().dur) break;
        setQStatus(
          `Qwen (${gpu ? "GPU" : "işlemci"}) ${fiil} ${i + 1}/${queue.length}${i || gpu ? "" : " (ilk açılış ~1 dk)"}...`,
        );
        await isle(f, gpu);
      }
      setQStatus(useTraining.getState().dur ? "Durduruldu." : bitti);
    } catch (e) {
      setQStatus("");
      showNotification((e as Error).message, true);
    } finally {
      if (bizActik) api("/api/qwen_oturum", { islem: "bitir" }).catch(() => {});
      setTraining({ yaziyor: false });
    }
  }
  const stop = () => {
    setTraining({ dur: true });
    setQStatus("Bu fotoğraftan sonra duracak...");
  };
  return { qDurum: qStatus, tur: kind, durdur: stop };
}
