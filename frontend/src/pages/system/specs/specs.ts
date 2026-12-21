// H3 ölçümlerinden grafik ve tablo için hesaplar (eski: specs.js)
import type { SpecRow } from "../types";

// Çözünürlük (MP) başına renk; listede olmayan gri
const MP_COLORS: Record<number, string> = {
  0.4: "var(--legacy-hex-257de0)",
  0.5: "var(--legacy-hex-e3b505)",
  0.6: "var(--legacy-hex-d94a6a)",
  0.68: "var(--legacy-hex-f47230)",
  1: "var(--legacy-hex-00b894)",
  1.3: "var(--legacy-hex-6a4ce2)",
  1.6: "var(--legacy-hex-ee7fac)",
};

export const mpColor = (mp: number) => MP_COLORS[mp] ?? "var(--legacy-hex-9c9c9c)";

export const RESULT_NAMES: Record<SpecRow["sonuc"], string> = {
  tamam: "Tamam",
  bekci: "Bekçi kesti",
  cokme: "Çöktü",
  hata: "Hata",
};

// Bekçinin kestiği ya da çöken üretim: o çözünürlüğün sınırını gösterir
const hitWall = (row: SpecRow) =>
  row.sonuc === "cokme" || row.sonuc === "bekci";

// Diskten devam eden (kısmi) ölçümün süresi eksik; grafikte ve ortalamada sayılmaz
export const finishedWithTime = (rows: SpecRow[]) =>
  measuredAttempts(rows).filter((row) => row.sonuc === "tamam" && row.toplam_sn > 0 && !row.kismi);

export const productionMinutes = (row: SpecRow) => (row.toplam_sn ?? 0) / 60;

// Raw measured attempts, including failures and partial runs. Their elapsed time
// is not a full-production time; keep them out of the existing band statistics.
export type MeasuredAttempt = SpecRow & { toplam_sn: number };

export function measuredAttempts(rows: SpecRow[]): MeasuredAttempt[] {
  return rows.filter((row): row is MeasuredAttempt =>
    typeof row.toplam_sn === "number" &&
    Number.isFinite(row.toplam_sn) && row.toplam_sn >= 0 &&
    Number.isFinite(row.sn) && row.sn > 0,
  );
}


// Sıralı dizide yüzdelik (doğrusal ara değer)
function percentile(sorted: number[], p: number) {
  const i = (sorted.length - 1) * p;
  const lo = Math.floor(i);
  const hi = Math.ceil(i);
  return sorted[lo] + (sorted[hi] - sorted[lo]) * (i - lo);
}

// Bir çözünürlükte aynı video süresinin üretim süreleri (dk).
// Alan ölçümlerin ortadaki yarısı (%25–%75): tek aykırı ölçüm alanı şişirmesin.
export interface Band {
  sn: number;
  low: number;
  high: number;
  min: number;
  max: number;
  mean: number;
  count: number;
}

export function bands(rows: SpecRow[], mp: number): Band[] {
  const groups = new Map<number, number[]>();
  for (const row of finishedWithTime(rows)) {
    if (row.mp !== mp) continue;
    const sn = Number(row.sn);
    groups.set(sn, [...(groups.get(sn) ?? []), productionMinutes(row)]);
  }
  return [...groups]
    .map(([sn, minutes]) => ({
      sn,
      low: percentile(
        minutes.sort((a, b) => a - b),
        0.25,
      ),
      high: percentile(minutes, 0.75),
      min: Math.min(...minutes),
      max: Math.max(...minutes),
      mean: minutes.reduce((sum, m) => sum + m, 0) / minutes.length,
      count: minutes.length,
    }))
    .sort((a, b) => a.sn - b.sn);
}

// Eksen aralığı: değerlerin en küçüğü–en büyüğü, biraz pay ve yuvarlak adımla (grafik veriye yakınlaşsın)
export function niceRange(values: number[], ticks = 6) {
  let lo = Math.min(...values);
  let hi = Math.max(...values);
  if (!Number.isFinite(lo) || !Number.isFinite(hi)) [lo, hi] = [0, 16];
  if (hi - lo < 1) [lo, hi] = [lo - 0.5, hi + 0.5];
  const pad = (hi - lo) * 0.04;
  const raw = (hi - lo + 2 * pad) / ticks;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((v) => v >= raw)!;
  return {
    lo: Math.max(0, Math.floor((lo - pad) / step) * step),
    hi: Math.ceil((hi + pad) / step) * step,
    step,
  };
}

export const resolutions = (rows: SpecRow[]) =>
  [...new Set(rows.map((row) => row.mp))].sort((a, b) => a - b);

// Çözünürlük başına sınır çizgisi. Duvar: başarılı en uzun videodan daha uzun olup çöken / kesilen en kısa süre.
// Başarılı en uzunun altındaki çökmeler sınır değil (o an RAM'i başka şey dolduruyordu):
// yalnız onlar varsa çizgi "ulaşılan" en uzun süreyi gösterir.
export interface Limit {
  mp: number;
  sn: number;
  kind: "wall" | "reached";
}

export function limits(rows: SpecRow[]): Limit[] {
  const result: Limit[] = [];
  for (const mp of resolutions(rows)) {
    const own = rows.filter((row) => row.mp === mp);
    const done = own.filter((row) => row.sonuc === "tamam").map((r) => r.sn);
    const longest = done.length ? Math.max(...done) : -Infinity;
    const crashes = own.filter(hitWall).map((row) => row.sn);
    const above = crashes.filter((sn) => sn > longest);
    if (above.length) result.push({ mp, sn: Math.min(...above), kind: "wall" });
    else if (crashes.length) result.push({ mp, sn: longest, kind: "reached" });
  }
  return result;
}

// Aynı süredeki sınırlar tek etikette (üst üste binmesin)
export function limitLevels(rows: SpecRow[]) {
  const levels = new Map<number, Limit[]>();
  for (const limit of limits(rows))
    levels.set(limit.sn, [...(levels.get(limit.sn) ?? []), limit]);
  return [...levels.values()];
}

const LIMIT_TEXT = { wall: "duvar", reached: "ulaşılan" } as const;

// "0.68 MP ulaşılan · 1 / 1.6 MP duvar: 10 sn"
export function limitLabel(group: Limit[]) {
  const parts = (["reached", "wall"] as const)
    .map((kind) => group.filter((limit) => limit.kind === kind))
    .filter((same) => same.length)
    .map(
      (same) =>
        `${same.map((l) => l.mp).join(" / ")} MP ${LIMIT_TEXT[same[0].kind]}`,
    );
  return `${parts.join(" · ")}: ${group[0].sn} sn`;
}

export function summaryRow(rows: SpecRow[], mp: number) {
  const all = rows.filter((row) => row.mp === mp);
  const done = all.filter((row) => row.sonuc === "tamam");
  const timed = finishedWithTime(all);

  const longest = done.length
    ? `${Math.max(...done.map((r) => r.sn))} sn`
    : "—";
  const wall = limits(all).find((limit) => limit.kind === "wall")?.sn;

  // Video saniyesi başına üretim dakikası
  let minutesPerSecond = "—";
  if (timed.length) {
    const minutes = timed.reduce((sum, r) => sum + productionMinutes(r), 0);
    const seconds = timed.reduce((sum, r) => sum + r.sn, 0);
    minutesPerSecond = (minutes / seconds).toFixed(2);
  }

  return {
    total: all.length,
    done: done.length,
    failed: all.length - done.length,
    longest,
    wall: wall === undefined ? "—" : `${wall} sn`,
    minutesPerSecond,
  };
}
