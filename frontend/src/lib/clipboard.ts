// Panoya kopyalama. Telefonda http üzerinden (dododo.local) clipboard API yok; o zaman eski yol kullanılır.
export async function copyToClipboard(text: string) {
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    const area = document.createElement("textarea");
    area.value = text;
    document.body.append(area);
    area.select();
    document.execCommand("copy");
    area.remove();
  }
}
