// sira-yeni.js siraFarklar / siraBaslik: promptlar cogu kez ayni baslar; her isin en benzer isten farkli kismi baslik olur.
import type { QueueItem } from "../api/types";

const FARK_KELIME = 7;
const kelimeler = (m?: string) =>
  String(m || "")
    .replace(/^[ \t]*[A-Z][A-Z /&]{2,}:[ \t]*/gm, " ")
    .split(/\s+/)
    .filter(Boolean);
const compare = (k: string) =>
  k.toLocaleLowerCase("tr").replace(/[^\p{L}\p{N}]+/gu, "");

export function getQueueDifferences(list: QueueItem[]) {
  const gruplar = new Map<
    string,
    { metin: string; uyeler: { id: number; sira: number }[] }
  >();
  list.forEach((x, i) => {
    const text = (x.ayar?.en || x.prompt)?.trim();
    if (!text) return;
    const identity = JSON.stringify([x.tur, text]);
    const grup = gruplar.get(identity) ?? { metin: text, uyeler: [] };
    grup.uyeler.push({ id: x.id, sira: i + 1 });
    gruplar.set(identity, grup);
  });
  const jobs = [...gruplar.values()].map(({ metin: text, uyeler }) => {
    const k = kelimeler(text);
    return { uyeler, k, n: k.map(compare) };
  });
  const farklar = new Map<number, { ozet: string; grup?: string }>();
  for (const a of jobs) {
    let enIyi: { bas: number; son: number } | null = null;
    for (const b of jobs) {
      if (b === a) continue;
      let start = 0;
      while (start < a.n.length && start < b.n.length && a.n[start] === b.n[start])
        start++;
      let last = 0;
      while (
        last < a.n.length - start &&
        last < b.n.length - start &&
        a.n[a.n.length - 1 - last] === b.n[b.n.length - 1 - last]
      )
        last++;
      if (!enIyi || start + last > enIyi.bas + enIyi.son) enIyi = { bas: start, son: last };
    }
    const tamEslesme = !!enIyi && enIyi.bas + enIyi.son >= a.k.length;
    const start = tamEslesme ? 0 : (enIyi?.bas ?? 0);
    const last = tamEslesme ? 0 : (enIyi?.son ?? 0);
    const segment = a.k.slice(start, Math.min(start + FARK_KELIME, a.k.length - last));
    const hasMore = start + segment.length < a.k.length;
    const ozet = `${start ? "…" : ""}${segment.join(" ").replace(/[,.;:]+$/, "")}${hasMore ? "…" : ""}`;
    a.uyeler.forEach(({ id }, i) =>
      farklar.set(id, {
        ozet,
        grup:
          a.uyeler.length > 1
            ? `Prompt #${a.uyeler[0].sira} · ${i + 1}/${a.uyeler.length}`
            : undefined,
      }),
    );
  }
  return farklar;
}

export function getQueueTitle(
  x: QueueItem,
  farklar: ReturnType<typeof getQueueDifferences>,
) {
  const fark = farklar.get(x.id)?.ozet;
  if (!fark) return x.baslik;
  const p = String(x.prompt || "");
  const etiket = p.split("\n\n→")[1] != null ? p.split("\n\n→")[0].trim() : "";
  if (etiket && (x.baslik || "").endsWith(etiket)) return x.baslik;
  const ilk = kelimeler(x.prompt).slice(0, 2).join(" "),
    b = x.baslik || "";
  const i = ilk ? b.indexOf(ilk.slice(0, 12)) : -1;
  let kind =
    i > 0
      ? b.slice(0, i)
      : b.includes(" · ")
        ? b.slice(0, b.lastIndexOf(" · "))
        : "";
  kind = kind.replace(/[A-Z][A-Z /&]{2,}:\s*$/, "").replace(/\s*·\s*$/, "");
  return kind ? `${kind} · ${fark}` : fark;
}

// sira-sure.js: calisan isin kalani + siradakilerin tahmini
export function getQueueTotals(
  list: QueueItem[],
  runningRemaining: number | null,
  running: boolean,
) {
  let sn = 0,
    eksik = false,
    approval = false;
  if (running) {
    if (runningRemaining == null || runningRemaining <= 0) eksik = true;
    else sn += runningRemaining;
  }
  for (const x of list) {
    const t = x.tahmin || {};
    if (t.sn == null) eksik = true;
    else sn += t.sn;
    if (t.onay) approval = true;
  }
  return { sn, eksik, onay: approval };
}
