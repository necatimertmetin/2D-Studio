type TimingInput = {
  lyrics: string;
  description: string;
  bpm: number;
  meter: number;
  language: string;
  delivery?: VocalDelivery | "auto";
};

export type VocalDelivery = "balanced" | "fast" | "sustained" | "spoken";

// Heuristic phrasing assumptions, expressed per quarter-note beat.
const profiles: Record<VocalDelivery, { normal: number; fast: number; maxRate: number; normalRate: number; breath: number; phraseLines: number }> = {
  balanced:  { normal: 1.45, fast: 2,   maxRate: 5.5, normalRate: 3.6, breath: 0.65, phraseLines: 2 },
  fast:      { normal: 2.2,  fast: 3.5, maxRate: 8,   normalRate: 5.8, breath: 0.35, phraseLines: 4 },
  sustained: { normal: 1.05, fast: 1.8, maxRate: 5,   normalRate: 2.8, breath: 1,    phraseLines: 2 },
  spoken:    { normal: 2,    fast: 3,   maxRate: 5.5, normalRate: 3.8, breath: 0.5,  phraseLines: 2 },
};

function detectDelivery(description: string): VocalDelivery {
  if (/spoken.?word|narrat(?:ed|ion)|konuşmalı|anlatıcı/i.test(description)) return "spoken";
  if (/\brap\b|\bhip[ -]?hop\b|\btrap\b|double.?time|rapid vocal|fast vocal|hızlı vokal/i.test(description)) return "fast";
  if (/sustained|long notes|uzun notalar|legato|slow vocal|yavaş vokal|ballad/i.test(description)) return "sustained";
  return "balanced";
}

// Approximate sung syllables. Japanese is counted in morae.
function units(text: string, language: string): number {
  const words = text.toLowerCase().match(/[\p{L}\p{M}]+/gu) ?? [];
  return words.reduce((total, word) => {
    if (language === "ja") {
      const chars = [...word];
      const count = chars.reduce((n, char) => n + (/[ゃゅょぁぃぅぇぉャュョァィゥェォ]/u.test(char) ? 0 :
        /[\p{Script=Han}]/u.test(char) ? 2 : 1), 0);
      return total + Math.max(1, count);
    }
    const vowels = language === "tr" ? /[aeıioöuü]/gu : language === "de" ? /[aeiouäöüy]+/gu :
      language === "es" ? /[aeiouáéíóúü]+/gu : /[aeiouy]+/gu;
    let count = (word.match(vowels) ?? []).length;
    if (language === "en" && count > 1 && /[^aeiou]e$/.test(word) && !/[^aeiou]le$/.test(word)) count--;
    return total + Math.max(1, count);
  }, 0);
}

export function estimateLyricTiming({ lyrics, description, bpm, meter, language, delivery = "auto" }: TimingInput) {
  if (!lyrics.trim() || !Number.isFinite(bpm) || bpm < 10 || bpm > 300 || ![2, 3, 4, 6].includes(meter)) return null;
  // BPM is interpreted as quarter notes per minute, including for 6/4.
  const beatSeconds = 60 / bpm;
  const resolvedDelivery = delivery === "auto" ? detectDelivery(description) : delivery;
  const profile = profiles[resolvedDelivery];
  const japanese = language === "ja";
  const normalPerBeat = profile.normal * (japanese ? 1.12 : 1);
  const fastPerBeat = profile.fast * (japanese ? 1.12 : 1);
  let section = "";
  let sectionHasWords = false;
  let multiplier = 1;
  let minimumBeats = 0, idealBeats = 0, upperBeats = 0;
  let syllables = 0, lines = 0, instrumentalBars = 0;
  let minPhrase = 0, idealPhrase = 0, upperPhrase = 0;
  let phraseLines = 0;
  const flush = () => {
    if (!phraseLines) return;
    minimumBeats += Math.ceil(minPhrase / meter) * meter * multiplier;
    idealBeats += Math.ceil(idealPhrase / meter) * meter * multiplier;
    upperBeats += Math.ceil(upperPhrase / meter) * meter * multiplier;
    minPhrase = idealPhrase = upperPhrase = phraseLines = 0;
  };
  const seenSections = new Set<string>();
  const finishSection = () => {
    if (!section || !/instrumental|intro|outro|interlude|solo|overture|giriş|ara müzik|çalgı/.test(section)) return;
    if (sectionHasWords) return;
    const explicit = section.match(/(\d+)\s*(?:bars?|measures?|ölçü)/);
    const extended = /extended|long|uzun/.test(section) ||
      (/intro|overture|giriş/.test(section) && /extended instrumental|long instrumental|uzun (?:bir )?(?:giriş|intro)/i.test(description));
    instrumentalBars += (explicit ? Math.min(64, Math.max(1, Number(explicit[1]))) : extended ? 8 : 4) * multiplier;
  };
  for (const raw of lyrics.split(/\r?\n/)) {
    const line = raw.trim();
    if (!line) { flush(); continue; }
    const tag = line.match(/^\[([^\]]+)\]$|^\(([^)]+)\)$/);
    if (tag) {
      flush();
      finishSection();
      sectionHasWords = false;
      const label = (tag[1] || tag[2]).toLowerCase();
      const repeat = label.match(/(?:x|×|repeat\s*|tekrar\s*)(\d+)/);
      multiplier = Math.max(1, Math.min(8, Number(repeat?.[1] || 1)));
      section = label;
      seenSections.add(label);
      continue;
    }
    if (/instrumental|interlude|solo|overture/.test(section) && !/vocal|spoken|sung/.test(section)) continue;
    const clean = line.replace(/\[[^\]]*\]|\([^)]*\)/g, "").trim();
    const n = units(clean, language);
    if (!n) continue;
    sectionHasWords = true;
    syllables += n * multiplier;
    lines += multiplier;
    const spoken = /spoken|dialog|konuşma|recitat/.test(section);
    const sectionStyle = spoken ? profiles.spoken : /rap|double.?time/.test(section) ? profiles.fast :
      /melodic|sung|melodik/.test(section) && resolvedDelivery !== "balanced" ? profiles.balanced : profile;
    const sectionNormal = sectionStyle.normal * (japanese ? 1.12 : 1);
    const sectionFast = sectionStyle.fast * (japanese ? 1.12 : 1);
    const maxRate = sectionStyle.maxRate * (japanese ? 1.15 : 1);
    const normalRate = sectionStyle.normalRate * (japanese ? 1.2 : 1);
    minPhrase += Math.max(n / sectionFast, n / maxRate / beatSeconds) + 0.25;
    idealPhrase += Math.max(n / sectionNormal, n / normalRate / beatSeconds) + sectionStyle.breath;
    upperPhrase += Math.max(n / (sectionNormal * 0.78), n / (normalRate * 0.8) / beatSeconds) + 1;
    phraseLines++;
    // Short adjacent lines can share a bar; close on a two-line phrase.
    if (phraseLines >= profile.phraseLines) flush();
  }
  flush();
  finishSection();
  if (!lines) return null;
  // Allow a short opening and ending when the lyrics do not specify them.
  const boundaryBars = (seenSections.size === 0 || ![...seenSections].some(s => /intro|overture|giriş/.test(s)) ? 2 : 0) +
    (![...seenSections].some(s => /outro|ending|sonuç/.test(s)) ? 2 : 0);
  const extra = (instrumentalBars + boundaryBars) * meter;
  const seconds = (beats: number) => Math.ceil((beats + extra) * beatSeconds);
  const minimum = seconds(minimumBeats);
  const recommended = Math.max(minimum, seconds(idealBeats));
  const upper = Math.max(recommended, seconds(upperBeats));
  return { minimum, recommended, upper, syllables, lines, instrumentalBars: instrumentalBars + boundaryBars,
    bpm, meter, normalPerBeat: Number(normalPerBeat.toFixed(2)), fastPerBeat: Number(fastPerBeat.toFixed(2)),
    delivery: resolvedDelivery };
}
