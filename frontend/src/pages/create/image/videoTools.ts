// video-kare.js karsiliklari: video yukleme, yerelde oynatma ve kare alma (Fotograftan kare secici).
/* eslint-disable @typescript-eslint/no-explicit-any */
export const IS_TOUCH_DEVICE = matchMedia("(pointer: coarse)").matches;
export const formatVideoTime = (t: number) =>
  `${Math.floor(t / 60)}:${(t % 60).toFixed(2).padStart(5, "0")}`;

function uploadWithProgress<T>(
  path: string,
  file: File,
  alanlar: Record<string, unknown>,
  ilerle?: (o: number) => void,
) {
  return new Promise<T>((coz, reddet) => {
    const x = new XMLHttpRequest(),
      fd = new FormData();
    fd.append("video", file);
    for (const [k, v] of Object.entries(alanlar)) fd.append(k, String(v));
    x.open("POST", path);
    x.upload.onprogress = (e) => {
      if (e.lengthComputable && ilerle) ilerle(e.loaded / e.total);
    };
    x.upload.onload = () => ilerle?.(1); // yukleme bitti, sunucu isliyor
    x.onload = () => {
      let j: any = {};
      try {
        j = JSON.parse(x.responseText);
      } catch {
        /* bos */
      }
      if (x.status < 300) coz(j);
      else
        reddet(
          new Error(j.hata || j.error || `Yükleme başarısız (${x.status})`),
        );
    };
    x.onerror = () => reddet(new Error("Bağlantı koptu; video yüklenemedi."));
    x.send(fd);
  });
}
// tarayici oynatamazsa (ya da GIF) tum video yuklenir, sunucu onizleme yapar
export const uploadVideo = (file: File, ilerle?: (o: number) => void) =>
  uploadWithProgress<{ id: string; sure: number; fps: number }>(
    "/api/v1/videos/reference/upload",
    file,
    {},
    ilerle,
  );

// Video yuklemeden tarayicida oynar mi: {sure} | null
export function loadLocalVideo(url: string, timeout = 8000) {
  return new Promise<{ sure: number } | null>((coz) => {
    const t = document.createElement("video");
    let bitti = false;
    const last = (r: { sure: number } | null) => {
      if (bitti) return;
      bitti = true;
      clearTimeout(z);
      t.removeAttribute("src");
      t.load();
      coz(r);
    };
    const z = setTimeout(() => last(null), timeout);
    t.muted = true;
    t.playsInline = true;
    t.preload = "metadata";
    t.onloadedmetadata = () =>
      last(
        t.videoWidth > 0 && isFinite(t.duration) && t.duration > 0
          ? { sure: t.duration }
          : null,
      );
    t.onerror = () => last(null);
    t.src = url;
  });
}
// Yerel videonun o anki karesi (telefonda duran video siyah kalmasin)
export function captureLocalFrame(v: HTMLVideoElement) {
  return new Promise<Blob | null>((coz) => {
    let oldu = false;
    const ciz = () => {
      if (oldu) return;
      oldu = true;
      if (!v.videoWidth) return coz(null);
      const c = document.createElement("canvas");
      c.width = v.videoWidth;
      c.height = v.videoHeight;
      c.getContext("2d")!.drawImage(v, 0, 0);
      c.toBlob(coz, "image/jpeg");
    };
    if ("requestVideoFrameCallback" in v)
      (v as any).requestVideoFrameCallback(ciz);
    setTimeout(ciz, 400);
  });
}
