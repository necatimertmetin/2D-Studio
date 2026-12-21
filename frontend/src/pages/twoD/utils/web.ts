// Web sonuçları için küçük yardımcılar

export const isWebUrl = (url?: string) => /^https?:\/\//i.test(url ?? "");

export function hostName(url: string) {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
}
