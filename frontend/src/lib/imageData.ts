// gorsel.js kucult / pngAsil: Qwen'e giden kucuk JPEG kopya ve (PNG ise) asil dosya, base64
export async function resizeImage(
  file: File | null,
  kenar = 768,
): Promise<string | null> {
  if (!file) return null;
  try {
    const bmp = await createImageBitmap(file),
      k = Math.min(1, kenar / Math.max(bmp.width, bmp.height));
    const c = document.createElement("canvas");
    c.width = Math.round(bmp.width * k);
    c.height = Math.round(bmp.height * k);
    c.getContext("2d")!.drawImage(bmp, 0, 0, c.width, c.height);
    return c.toDataURL("image/jpeg", 0.85).split(",")[1];
  } catch {
    return null;
  }
}
export const isOriginalPng = (d: File | null) =>
  d?.type !== "image/png"
    ? Promise.resolve(null)
    : new Promise<string | null>((ok) => {
        const r = new FileReader();
        r.onload = () => ok(String(r.result).split(",")[1]);
        r.onerror = () => ok(null);
        r.readAsDataURL(d);
      });
