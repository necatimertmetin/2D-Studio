// prompt-cip.js birebir portu: LoRA tetikleri ve hazir ekler prompt kutusuna yazilmaz, cip olarak durur;
// gonderirken cipUygula birlestirir. Durum taslak.g_cipler; LoRA kaldirilinca o LoRA'nin cipleri gorunmez.
import type { KreaLora } from "../api/endpoints";
import type { PromptChip, Draft } from "../state/draft";

type H = {
  metin: string;
  ad?: string;
  emoji?: string;
  grup?: string;
  yer?: string;
  sira?: number;
  etiket?: string[];
  degis?: any;
  tek?: boolean;
  gizli?: boolean;
};

export const getSelectedLoras = (t: Draft, l: KreaLora[]) =>
  l
    .filter((x) => t.g_loralar?.[x.dosya] != null)
    .map((x) => ({ ...x, guc: t.g_loralar![x.dosya] }));
export const getChips = (t: Draft) =>
  (t.g_cipler || []).filter((c) => t.g_loralar?.[c.dosya] != null);
const cipHazir = (c: PromptChip, l: KreaLora[]): H =>
  (l.find((x) => x.dosya === c.dosya)?.hazirlar as H[] | undefined)?.find(
    (h) => h.metin === c.metin,
  ) || c;
const etiket = (h: H) => h.etiket || [];
function cakisir(a: H, b: H) {
  const ea = etiket(a);
  return etiket(b).find((t) => {
    const [k, v] = t.split(":");
    return ea.some((x) => {
      const [k2, v2] = x.split(":");
      return k2 === k && v2 !== v;
    });
  });
}
const ayniYuva = (c: PromptChip, file: string, grup: string) =>
  c.dosya === file && c.tur === "hazir" && (c.grup || "") === grup;
export const getIncompatibleChips = (t: Draft, l: KreaLora[], file: string, h: H) =>
  getChips(t).filter(
    (c) =>
      c.tur === "hazir" &&
      c.metin !== h.metin &&
      !ayniYuva(c, file, h.grup || "") &&
      cakisir(cipHazir(c, l), h),
  );

// ayni LoRA'nin ayni tur+gruptaki cipi yerine gecer; uyumsuzlar cikar. Doner: cikarilanlar (taslak t yerinde degisir)
export function addChip(
  t: Draft,
  l: KreaLora[],
  kind: "tetik" | "hazir",
  lora: KreaLora,
  name: string,
  text: string,
  h: H = { metin: text },
) {
  const grup = h.grup || "";
  const cikan =
    kind === "hazir" ? getIncompatibleChips(t, l, lora.dosya, { ...h, metin: text }) : [];
  const cikanText = new Set(cikan.map((c) => c.dosya + "\u0000" + c.metin));
  t.g_cipler = (t.g_cipler || []).filter(
    (c) =>
      !(c.dosya === lora.dosya && c.tur === kind && (c.grup || "") === grup) &&
      !cikanText.has(c.dosya + "\u0000" + c.metin),
  );
  t.g_cipler.push({
    tur: kind,
    dosya: lora.dosya,
    ad: name,
    metin: text,
    grup,
    yer: h.yer || "",
    sira: h.sira || 0,
    ...(h.etiket ? { etiket: h.etiket } : {}),
    ...(h.degis ? { degis: h.degis, tek: !!h.tek } : {}),
  });
  return cikan;
}

function birlestir(text: string, cs: PromptChip[], l: KreaLora[]) {
  let v = text.trim();
  const tetikli = (c: PromptChip) => !!l.find((x) => x.dosya === c.dosya)?.tetik;
  const s = (c: PromptChip) => c.sira || 0;
  const ilk = cs
    .filter((c) => c.tur === "hazir" && c.yer === "bas" && !v.includes(c.metin))
    .sort((a, b) => s(a) - s(b))
    .map((c) => c.metin);
  const startReady = cs
    .filter(
      (c) => c.tur === "hazir" && !c.yer && tetikli(c) && !v.includes(c.metin),
    )
    .sort((a, b) => s(a) - s(b))
    .map((c) => c.metin);
  const last = cs
    .filter((c) => c.tur === "hazir" && c.yer === "son" && !v.includes(c.metin))
    .map((c) => c.metin);
  for (const c of cs
    .filter((c) => c.tur === "hazir" && !c.yer && !tetikli(c))
    .sort((a, b) => s(a) - s(b))) {
    if (v.includes(c.metin)) continue;
    const i = v.search(/\bBackground\b/);
    v = i > 0 ? `${v.slice(0, i)}${c.metin} ${v.slice(i)}` : `${v} ${c.metin}`;
  }
  const basa = cs
    .filter(
      (c) =>
        c.tur === "tetik" && !v.toLowerCase().includes(c.metin.toLowerCase()),
    )
    .map((c) => `Photo of ${c.metin}.`);
  return [...basa, ...ilk, ...startReady, v, ...last]
    .join(" ")
    .replace(/ {2,}/g, " ")
    .trim();
}
export function applyChips(t: Draft, l: KreaLora[], text: string) {
  const hepsi = getChips(t),
    deg = (c: PromptChip) => cipHazir(c, l).degis || c.degis,
    tekIs = (c: PromptChip) => !!deg(c) && !!(cipHazir(c, l).tek ?? c.tek);
  const tekler = hepsi.filter(tekIs);
  let s = birlestir(
    text,
    hepsi.filter((c) => !tekIs(c)),
    l,
  );
  for (const c of [...tekler, ...hepsi.filter((c) => !tekIs(c) && deg(c))]) {
    const d = deg(c),
      ciftler: [string, string][] = typeof d[0] === "string" ? [d] : d,
      yazilan: string[] = [];
    for (const [previous, next] of ciftler) {
      if (!s.includes(previous) || yazilan.some((y) => y.includes(previous))) continue;
      s = s.replace(previous, next);
      yazilan.push(next);
    }
    if (!yazilan.length && tekIs(c) && !s.includes(c.metin)) {
      const i = s.search(/\bBackground\b/);
      s =
        i > 0 ? `${s.slice(0, i)}${c.metin} ${s.slice(i)}` : `${s} ${c.metin}`;
    }
  }
  return s.replace(/ {2,}/g, " ").trim();
}
// kutudaki metinde secili LoRA'larin tetik / hazir ekleri varsa cipe tasir (eski taslak). Doner: yeni metin
export function extractChips(t: Draft, l: KreaLora[], text: string) {
  let v = text;
  for (const x of getSelectedLoras(t, l)) {
    const h = ((x.hazirlar as H[] | undefined) || []).find((h) =>
      v.includes(h.metin),
    );
    if (h) {
      v = v.replace(h.metin, "");
      addChip(t, l, "hazir", x, `${h.emoji || ""} ${h.ad}`.trim(), h.metin, h);
    }
    if (x.tetik) {
      const re = new RegExp(
        `Photo of ${x.tetik.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\.?\\s*`,
        "i",
      );
      if (re.test(v)) {
        v = v.replace(re, "");
        addChip(t, l, "tetik", x, x.ad, x.tetik);
      }
    }
  }
  return v.replace(/ {2,}/g, " ").trim();
}
